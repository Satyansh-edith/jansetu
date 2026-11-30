import {packageLocal} from './package-local.mjs';
import {mkdir,copyFile,cp,rm,readFile} from 'node:fs/promises';
const kb=JSON.parse(await readFile('data/schemes_kb.json','utf8'));
if(!kb.schemes.length)throw Error('Empty catalogue');
await rm('dist',{recursive:true,force:true});await mkdir('dist',{recursive:true});
await cp('frontend','dist',{recursive:true});
await copyFile('data/schemes_kb.json','dist/schemes.json');
await copyFile('yojana_sahayak/assets/landscape.png','dist/landscape.png');
console.log(`Built JanSetu with ${kb.schemes.length} schemes`);

await packageLocal();
