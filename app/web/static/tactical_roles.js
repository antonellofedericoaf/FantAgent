const tacticalRolesNav=document.createElement("button");
tacticalRolesNav.className="nav";
tacticalRolesNav.dataset.view="tactical-roles";
tacticalRolesNav.textContent="Ruoli tattici";
document.querySelector(".sidebar nav").insertBefore(tacticalRolesNav,document.querySelector('[data-view="transfers"]'));
tacticalRolesNav.onclick=()=>showView("tactical-roles");

const tacticalRoleValues=["goalkeeper","right_back","centre_back","left_back","right_wing_back","left_wing_back","defensive_midfield","central_midfield","right_midfield","left_midfield","attacking_midfield","right_winger","left_winger","second_striker","centre_forward"];
const tacticalRoleOptionsHtml=(selected=[],includeEmpty=false)=>{
  const selectedRoles=new Set(Array.isArray(selected)?selected:[selected]);
  const roles=includeEmpty?["",...tacticalRoleValues]:tacticalRoleValues;
  return roles.map(role=>'<option value="'+role+'"'+(selectedRoles.has(role)?" selected":"")+'>'+(role?tacticalRoleLabel(role):"Nessuno")+"</option>").join("");
};
const broadPositionLabel=value=>({
  goalkeeper:"Portiere",
  defender:"Difensore",
  midfielder:"Centrocampista",
  forward:"Attaccante",
}[value]||value||"-");

async function loadTacticalRoles(){
  const target=$("#tactical-roles-table");
  target.innerHTML='<div class="analysis-empty">Caricamento ruoli tattici…</div>';
  try{
    const rows=await api("/api/tactical-roles");
    const teams=[...new Set(rows.map(row=>row.team))].sort((a,b)=>a.localeCompare(b,"it"));
    const teamFilter=$("#tactical-team-filter");
    const roleFilter=$("#tactical-role-filter");
    if(teamFilter.options.length===1)teamFilter.innerHTML='<option value="">Tutte</option>'+teams.map(team=>'<option>'+esc(team)+'</option>').join("");
    const render=()=>{
      const search=$("#tactical-player-filter").value.trim().toLowerCase();
      const filtered=rows.filter(row=>
        (!search||row.player.toLowerCase().includes(search))&&
        (!teamFilter.value||row.team===teamFilter.value)&&
        (roleFilter.value!=="missing"||(!row.fotmob_primary&&!row.manual_primary))
      );
      const roleTable=table(filtered,[
        ["Calciatore","player",(value,row)=>'<a class="player-link" data-player-id="'+row.player_id+'" data-team="'+esc(row.team)+'">'+esc(value)+"</a>"],
        ["Squadra","team"],
        ["Ruolo generale","position",value=>broadPositionLabel(value)],
        ["FotMob principale","fotmob_primary",value=>value?tacticalRoleLabel(value):"-"],
        ["FotMob alternativi","fotmob_alternatives",value=>(value||[]).map(tacticalRoleLabel).join(", ")||"-"],
        ["Manuale principale","manual_primary",(value,row)=>'<select class="manual-primary" data-id="'+row.player_id+'">'+tacticalRoleOptionsHtml(value||"",true)+"</select>"],
        ["Manuali alternativi","manual_alternatives",(value,row)=>'<label class="manual-alternatives-label"><select class="manual-alternatives" data-id="'+row.player_id+'" multiple size="4">'+tacticalRoleOptionsHtml(value||[])+'</select><small>Seleziona uno o più ruoli</small></label>'],
        ["","player_id",(value,row)=>'<button class="primary save-tactical-role" data-id="'+value+'">Salva ruoli</button>'],
      ]);
      target.innerHTML='<div class="tactical-catalog-count">'+filtered.length+' di '+rows.length+' calciatori</div>'+roleTable;
      bindPlayerLinks();
      document.querySelectorAll(".save-tactical-role").forEach(button=>button.onclick=async()=>{
        const id=button.dataset.id;
        const primary=document.querySelector('.manual-primary[data-id="'+id+'"]').value;
        if(!primary){toast("Seleziona il ruolo principale");return}
        const alternatives=[...document.querySelector('.manual-alternatives[data-id="'+id+'"]').selectedOptions]
          .map(option=>option.value)
          .filter(role=>role&&role!==primary);
        const positions=[primary,...alternatives];
        try{
          button.disabled=true;
          button.textContent="Salvataggio…";
          const saved=await api("/api/tactical-roles/manual",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({player_id:Number(id),positions})});
          const row=rows.find(item=>item.player_id===Number(id));
          if(row){
            row.manual_primary=saved.primary_position;
            row.manual_alternatives=(saved.positions||[]).slice(1);
            row.primary_position=saved.primary_position;
            row.positions=saved.positions||[];
            row.source="manual";
          }
          render();
          toast("Ruoli manuali salvati nel database");
        }catch(error){
          button.disabled=false;
          button.textContent="Salva ruoli";
          toast(error.message);
        }
      });
    };
    $("#tactical-player-filter").oninput=render;
    teamFilter.onchange=render;
    roleFilter.onchange=render;
    render();
  }catch(error){target.innerHTML='<div class="analysis-empty">'+esc(error.message)+"</div>"}
}

const baseShowViewForTacticalRoles=showView;
showView=function(id){
  baseShowViewForTacticalRoles(id);
  if(id==="tactical-roles"){
    $("#page-title").textContent="Ruoli tattici";
    loadTacticalRoles();
  }
};
