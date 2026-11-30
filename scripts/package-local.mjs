import {readFile,readdir,mkdir,writeFile} from 'node:fs/promises';
import {zipSync} from 'fflate';
// Explicit allowlist: never distribute .env, caches, feedback, recordings or git metadata.
export async function packageLocal(){
 const entries={};
 async function add(source,target=source){entries['jansetu/'+target]=new Uint8Array(await readFile(source))}
 async function pythonFiles(dir){for(const e of await readdir(dir,{withFileTypes:true})){if(e.isDirectory()&&!e.name.startsWith('.')&&e.name!=='__pycache__')await pythonFiles(`${dir}/${e.name}`);else if(e.isFile()&&e.name.endsWith('.py'))await add(`${dir}/${e.name}`)}}
 await pythonFiles('yojana_sahayak');
 for(const name of ['pyproject.toml','README.md','requirements.txt','data/schemes_kb.json','eval/golden.jsonl','eval/holdout.jsonl','yojana_sahayak/assets/landscape.png'])await add(name);
 for(const name of ['START-HERE.txt','setup-windows.bat','start-windows.bat'])await add('local-app/'+name,name);
 const zip=zipSync(entries,{level:6});await mkdir('dist/downloads',{recursive:true});await writeFile('dist/downloads/JanSetu-Local-App.zip',zip);await writeFile('dist/downloads/START-HERE.txt',await readFile('local-app/START-HERE.txt'));
 const guide=(await readFile('local-app/START-HERE.txt','utf8')).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
 await writeFile('dist/downloads/setup.html',`<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>JanSetu local setup</title><link rel="stylesheet" href="../style.css"><main><a class="source" href="../">Back to JanSetu</a><h1>Local setup</h1><pre style="white-space:pre-wrap;overflow-wrap:anywhere;font:inherit;line-height:1.8">${guide}</pre><a class="source" href="JanSetu-Local-App.zip" download>Download full app</a></main></html>`);
 console.log(`Local download: ${Object.keys(entries).length} files, ${(zip.length/1048576).toFixed(1)} MB`);
}
