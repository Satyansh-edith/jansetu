"""
JanSetu MCP server (stdio).

Tools
  * search_schemes(query, top_k)                 — semantic search over curated facts
  * get_scheme_details(scheme_name, field, language)
  * check_eligibility(scheme_name, user_context, language)
  * find_schemes_for_profile(description, age, language) — discovery
  * list_schemes()

Protocol hygiene: stdout carries JSON-RPC only. All logging goes to stderr and
the index is built at startup, before the first request.

    python -m yojana_sahayak.mcp.server      # or: yojana-mcp
"""

from __future__ import annotations

import json
import logging
import sys

from yojana_sahayak.kb import FIELDS, find_schemes, load_kb

log = logging.getLogger("yojana_sahayak.mcp")
_retriever = None


def _get_retriever():
    global _retriever
    if _retriever is None:
        from yojana_sahayak.rag.retriever import SchemeRetriever
        _retriever = SchemeRetriever()
        _retriever.build_index()
    return _retriever


def _lang(language: str) -> str:
    return "hi" if (language or "").lower() in ("hi", "hindi", "हिंदी") else "en"


def _resolve(scheme_name: str):
    """KB scheme(s) for a user-supplied name: alias match, then semantic fallback."""
    name = (scheme_name or "").strip()
    if not name:
        return []
    found = find_schemes(name)
    if found:
        return found
    hits = _get_retriever().retrieve(name, top_k=1, kb_only=True)
    if hits and hits[0]["score"] >= 0.6:
        return [load_kb().get(hits[0]["scheme_id"])]
    return []


def _scheme_card(s, lang: str, fields=FIELDS) -> dict:
    kb = load_kb()
    return {
        "scheme_id": s.id,
        "scheme": s.title(lang),
        "summary": s.summary[lang],
        **{f: s.text(f, lang) for f in fields},
        "source_url": s.source_url,
        "helpline": s.helpline,
        "level": s.level, "states": s.states, "checked": s.checked,
        "as_of": kb.as_of,
        "needs_review": s.review or None,
    }


# ── Tool implementations (plain functions — unit-testable) ────────────────────

def search_schemes(query: str, top_k: int = 3) -> list[dict]:
    """Semantic search. top_k is clamped to 1–10."""
    top_k = max(1, min(int(top_k or 3), 10))
    out = []
    for r in _get_retriever().retrieve(query, top_k=top_k):
        out.append({k: r.get(k) for k in
                    ("scheme_id", "scheme", "field", "lang", "text", "score", "source_url", "kind")})
    return out


def get_scheme_details(scheme_name: str, field: str | None = None, language: str = "en") -> dict:
    lang = _lang(language)
    if field and field not in FIELDS:
        return {"error": f"Unknown field '{field}'. Use one of: {', '.join(FIELDS)}."}
    schemes = _resolve(scheme_name)
    if not schemes:
        return {"error": f"No verified information for '{scheme_name}'.",
                "hint": "Call list_schemes for covered schemes, or search myscheme.gov.in."}
    if len(schemes) > 1:
        return {"ambiguous": True, "matches": [_scheme_card(s, lang, (field,) if field else FIELDS)
                                               for s in schemes]}
    return _scheme_card(schemes[0], lang, (field,) if field else FIELDS)


def check_eligibility(scheme_name: str, user_context: str = "", language: str = "en") -> dict:
    lang = _lang(language)
    schemes = _resolve(scheme_name)
    if not schemes:
        return {"available": False, "error": f"No verified information for '{scheme_name}'."}
    out = {"available": True, "results": []}
    for s in schemes:
        out["results"].append({
            "scheme_id": s.id, "scheme": s.title(lang),
            "eligibility_criteria": s.text("eligibility", lang),
            "age_range": [s.min_age, s.max_age], "for_gender": s.gender,
            "source_url": s.source_url, "as_of": load_kb().as_of,
        })
    if user_context:
        out["user_context"] = user_context
        out["note"] = ("Compare user_context with eligibility_criteria to decide; if facts are "
                       "missing (income, land, age), ask the user rather than guessing.")
    return out


def find_schemes_for_profile(description: str, age: int | None = None,
                             language: str = "en") -> dict:
    from yojana_sahayak.agent.discovery import match_schemes, profile_from_text
    lang = _lang(language)
    profile = profile_from_text(description or "")
    if age:
        profile.age = int(age)
        if profile.age >= 60:
            profile.audiences.add("senior")
    if profile.is_empty():
        return {"matches": [], "note": "Describe the person (e.g. 'widow, 45, BPL') or a need."}
    return {
        "profile": {"audiences": sorted(profile.audiences), "needs": sorted(profile.needs),
                    "age": profile.age, "gender": profile.gender, "state": profile.state},
        "matches": [{"scheme_id": m.scheme.id, "scheme": m.scheme.title(lang),
                     "summary": m.scheme.summary[lang], "why": m.reasons,
                     "missing_profile_fields": m.missing,
                     "status": "potential_match",
                     "level": m.scheme.level, "states": m.scheme.states, "checked": m.scheme.checked,
                     "as_of": load_kb().as_of,
                     "needs_review": m.scheme.review or None,
                     "source_url": m.scheme.source_url}
                    for m in match_schemes(profile)],
    }


def list_schemes() -> dict:
    kb = load_kb()
    retr = _get_retriever()
    return {
        "curated_count": len(kb.schemes),
        "curated": [{"scheme_id": s.id, "scheme": s.title("en"), "level": s.level, "states": s.states} for s in kb.schemes],
        "longtail_count": retr.stats.get("longtail_schemes", 0),
        "as_of": kb.as_of,
    }


# ── MCP wiring ────────────────────────────────────────────────────────────────

def _dump(fn, *args) -> str:
    try:
        return json.dumps(fn(*args), ensure_ascii=False, indent=2)
    except Exception as exc:
        log.exception("Tool failed")
        return json.dumps({"error": str(exc)}, ensure_ascii=False)


def create_mcp_server():
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError:
        try:
            from mcp.server.mcpserver import MCPServer as FastMCP
        except ImportError:
            print("Install MCP SDK: pip install 'yojana-sahayak[mcp]' (requires mcp<2.0)", file=sys.stderr)
            sys.exit(1)

    kb = load_kb()
    mcp = FastMCP("jansetu", instructions=(
        f"Indian government welfare scheme assistant. Verified facts (Hindi + English) for "
        f"{len(kb.schemes)} central and state schemes, as of {kb.as_of}, each with its official "
        f"source. Use find_schemes_for_profile when the user describes themselves, "
        f"get_scheme_details for a named scheme. Always pass the source_url on to the user."
    ))

    @mcp.tool(name="search_schemes")
    def _search_schemes(query: str, top_k: int = 3) -> str:
        """Semantic search over scheme facts (Hindi, Hinglish or English). top_k: 1–10."""
        return _dump(search_schemes, query, top_k)

    @mcp.tool(name="get_scheme_details")
    def _get_scheme_details(scheme_name: str, field: str = "", language: str = "en") -> str:
        """Facts for a scheme, e.g. 'PM Kisan', 'Ayushman Bharat', 'उज्ज्वला'.
        field (optional): eligibility | benefits | application_process | description.
        language: 'en' or 'hi'."""
        return _dump(get_scheme_details, scheme_name, field or None, language)

    @mcp.tool(name="check_eligibility")
    def _check_eligibility(scheme_name: str, user_context: str = "", language: str = "en") -> str:
        """Eligibility criteria for a scheme, plus age range and gender restriction.
        Pass user_context (e.g. 'farmer, 2 acres, UP') to compare against the criteria."""
        return _dump(check_eligibility, scheme_name, user_context, language)

    @mcp.tool(name="find_schemes_for_profile")
    def _find_schemes_for_profile(description: str, age: int = 0, language: str = "en") -> str:
        """Schemes a person may qualify for, from a description such as
        'widow, 45, poor family' or 'मैं किसान हूं, लोन चाहिए'. Returns reasons per match."""
        return _dump(find_schemes_for_profile, description, age or None, language)

    @mcp.tool(name="list_schemes")
    def _list_schemes() -> str:
        """All schemes with verified facts, plus the knowledge-base date."""
        return _dump(list_schemes)

    return mcp


def main() -> None:
    from yojana_sahayak.offline import enable_offline_if_ready
    enable_offline_if_ready()
    logging.basicConfig(stream=sys.stderr, level=logging.INFO,
                        format="%(levelname)s %(name)s: %(message)s")
    server = create_mcp_server()
    _get_retriever()          # build/load index before serving (keeps first call fast)
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
