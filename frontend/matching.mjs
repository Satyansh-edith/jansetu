// Transparent catalogue matching, not a complete government eligibility engine.
export function recommend(schemes, profile) {
  const audiences = new Set(profile.audiences || []);
  if (profile.age !== null && profile.age >= 60) audiences.add('senior');
  if (profile.gender === 'female') audiences.add('woman');
  return schemes.flatMap(s => {
    if (s.states?.length && !s.states.includes(profile.state)) return [];
    if (profile.age !== null && ((s.min_age != null && profile.age < s.min_age) || (s.max_age != null && profile.age > s.max_age))) return [];
    if (profile.gender && s.gender && s.gender !== 'any' && profile.gender !== s.gender) return [];
    if (s.requires?.length && !s.requires.some(a => audiences.has(a))) return [];
    const audience = s.audience.filter(a => audiences.has(a));
    const needs = s.needs.filter(n => profile.needs.includes(n));
    if (profile.needs.length && !needs.length) return [];
    if (!audience.length && !s.audience.includes('everyone')) return [];
    return [{scheme:s, audience, needs, score:audience.length*3+needs.length*5+(s.states?.length?2:0)}];
  }).sort((a,b)=>b.score-a.score);
}
export function namedSchemes(schemes, query) {
  const normalize=s=>s.toLocaleLowerCase().replace(/[^\p{L}\p{M}\p{N}]+/gu,' ').trim();
  const q=' '+normalize(query)+' ';
  return schemes.filter(s=>[s.name.en,s.name.hi,...(s.aliases||[])].some(a=>q.includes(' '+normalize(a)+' ')));
}
export function questionField(q) {
  if(/document|काग|दस्तावेज/i.test(q)) return 'documents';
  if(/apply|application|आवेदन|अप्लाई|kaise/i.test(q)) return 'application_process';
  if(/eligib|qualif|पात्र|योग्य/i.test(q)) return 'eligibility';
  if(/benefit|amount|लाभ|पैस|कितना|kitna|मिल/i.test(q)) return 'benefits';
  return 'description';
}
