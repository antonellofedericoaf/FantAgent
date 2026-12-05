
const {people,key,installed}=load("avatar_next_batch");
store("avatar_batch_"+key,people);
const root="\\\\wsl.localhost\\Ubuntu\\home\\antonellofederico\\projects\\FantAgent\\";
const encoder=Function("code",load("py64"));
async function python(code){
 code=code.replace(/[^\x00-\x7F]/g,c=>"\\u"+c.charCodeAt(0).toString(16).padStart(4,"0"));
 const encoded=encoder(code);
 let r=await tools.exec_command({cmd:"wsl.exe -d Ubuntu --cd /home/antonellofederico/projects/FantAgent --exec .venv/bin/python -c \"import sys;sys.tracebacklimit=0;exec(__import__('base64').b64decode('"+encoded+"'))\"",sandbox_permissions:"require_escalated",prefix_rule:["wsl.exe"],max_output_tokens:1000});
 while(r.session_id)r=await tools.write_stdin({session_id:r.session_id,chars:"",yield_time_ms:1000,max_output_tokens:1000});
 if(r.exit_code!==0)throw new Error(r.output);
}
const manifest="data/runtime/player_avatars/batch_20261205_"+key+".json";
const initial={status:"generating",ids:people.map(p=>p.id),installed_count:installed,started:new Date().toISOString(),mode:"built-in image_gen"};
await python("from pathlib import Path\nimport json\nPath('"+manifest+"').write_text(json.dumps("+JSON.stringify(initial)+",ensure_ascii=False,indent=2))\n");
const results=await Promise.all(people.map(async p=>{
 try{
  const prompt="Use case: stylized-concept. Asset type: original cartoon football player avatar for a dashboard, unmistakably drawn even at 72 pixels. Subject: "+p.name+". Input images: image 1 is ONLY appearance reference. Preserve these observed broad traits: "+p.traits+". Image 2 is ONLY the approved cartoon STYLE reference; match the graphic proportions and outlines, never copy its face or complexion. Create an original friendly, respectful sports caricature: oversized head, compact shoulders, slightly oversized expressive eyes, simplified geometric nose and mouth, very thick dark navy outlines, large FLAT color areas, ONE hard-edged shadow tone per material. Hair and facial hair in simple graphic shapes without individual strands. Keep image 1 skin tone, hair color and eye color. Centered forward-facing head and short shoulders in a square, all hair and ears inside with margin, pleasant relaxed smile. Plain unbranded sports shirt in "+(p.colors||"Cagliari red #a3213b and navy #17395c")+". No sponsor, badge or logo. Genuinely transparent RGBA background. No text, frame or watermark. Avoid all photorealism, pores, skin texture, realistic lighting, soft gradients, detailed hair and painterly rendering.";
  store("avatar_prompt_"+p.id,prompt);
  const r=await tools.image_gen__imagegen({prompt,referenced_image_paths:[root+"data\\runtime\\player_avatars\\references\\"+p.id+".png",root+"app\\web\\static\\player_avatars\\cartoon-v2\\5.png"],transparent_background:true});
  const hint=r.output_hint||"",win=hint.match(/as (C:\\[^\n]+?\.png) by default/)?.[1];
  store("avatar_result_"+p.id,{output_hint:hint});
  text({id:p.id,name:p.name,stage:"generated_pending_review"});
  generatedImage(r);
  if(!win)throw new Error("Missing file path for "+p.id);
  const entry={...p,prompt,source:win.replace(/^C:\\/,"/mnt/c/").replaceAll("\\","/"),status:"pending_visual_review"};
  await python("from pathlib import Path\nfrom PIL import Image\nimport json,shutil\nitem=json.loads("+JSON.stringify(JSON.stringify(entry))+")\nsource=Path(item['source']).resolve()\nassert source.is_relative_to(Path('/mnt/c/Users/antonello.federico/.codex/generated_images').resolve())\nwith Image.open(source) as im:\n assert im.mode=='RGBA' and im.getextrema()[-1][0]==0\npending=Path('output/player_avatar_previews/cartoon-v2/pending-review')\npending.mkdir(parents=True,exist_ok=True)\ntarget=pending/(item['id']+'.png')\nassert not target.exists()\nshutil.copyfile(source,target)\npending.joinpath(item['id']+'.json').write_text(json.dumps(item,ensure_ascii=False,indent=2))\n");
  return {id:p.id,status:"draft_saved_pending_visual_review"};
 }catch(e){return {id:p.id,status:"failed",error:String(e?.message||e)};}
}));
await python("from pathlib import Path\nimport json\np=Path('"+manifest+"');d=json.loads(p.read_text());d['status']='generation_finished';d['results']=json.loads("+JSON.stringify(JSON.stringify(results))+");p.write_text(json.dumps(d,ensure_ascii=False,indent=2))\n");
results.forEach(text);
