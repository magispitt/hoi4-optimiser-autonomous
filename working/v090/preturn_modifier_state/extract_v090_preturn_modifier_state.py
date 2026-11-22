#!/usr/bin/env python3
from __future__ import annotations
import argparse, hashlib, json, re, subprocess, tempfile
from pathlib import Path

RAW_SHA='9d98fb58837ce881ae5ec6d4e9c2ed86e85ff759edca0479cd4f88da56402bd3'
MELT_SHA='e28f46d6c834c07d8ab664c72b70dfc7d522d7627097d89e518ca0c9f6eb4b7b'
MELT_BYTES=71105580
DECODER_SHA='ac5c51bbca8881fef47c37b0c98407329ea5d08dbf5b1f6f3d6d9cd1aa167a5e'
DECODER_BYTES=6582576
ARCHIVE_SHA='76920b5bfd149bf2a202101ad6c04b1eb4bd4445ee5190eb47156fd1254c3651'
ARCHIVE_BYTES=2278246
ROOT_FP='v089root-c4adae098e248ab9a4268427'
ROOT_CANON='c4adae098e248ab9a4268427585caceb0dc183739243143df823459fa02e634e'
ACCEPTANCE='v089dateturn-db55ea810ebe06c4e8ca1891452c71d142c9bb4a14e58841e2a121aca438167d'
CLOCK='1940.3.8.24'


def sha(path: Path)->str:
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1<<20),b''): h.update(b)
    return h.hexdigest()

def canon_sha(obj)->str:
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()

def P(value, source_path=None, note=None):
    d={'presence':'PRESENT','value':value}
    if source_path:d['source_path']=source_path
    if note:d['note']=note
    return d

def A(reason, source_path=None):
    d={'presence':'ABSENT','value':None,'reason':reason}
    if source_path:d['source_path']=source_path
    return d

def U(value, reason, source_path=None):
    d={'presence':'PRESENT_SEMANTICS_UNRESOLVED','value':value,'reason':reason}
    if source_path:d['source_path']=source_path
    return d

def balanced_block(text:str,start:int):
    b=text.find('{',start)
    if b<0: raise ValueError('no brace')
    depth=0; ins=False; esc=False
    for i in range(b,len(text)):
        c=text[i]
        if ins:
            if esc: esc=False
            elif c=='\\': esc=True
            elif c=='"': ins=False
        else:
            if c=='"': ins=True
            elif c=='{': depth+=1
            elif c=='}':
                depth-=1
                if depth==0:return text[start:i+1]
    raise ValueError('unbalanced')

def assignment_blocks(text,key):
    pat=re.compile(r'(?m)^\s*'+re.escape(key)+r'=\{')
    return [balanced_block(text,m.start()) for m in pat.finditer(text)]

def named_blocks(text,name):
    pat=re.compile(r'(?m)^\s*'+re.escape(name)+r'=\{')
    return [balanced_block(text,m.start()) for m in pat.finditer(text)]

def scalar(block,key):
    m=re.search(r'(?m)^\s*'+re.escape(key)+r'=(?:"([^"]*)"|([^\s{}]+))',block)
    if not m:return None
    v=m.group(1) if m.group(1) is not None else m.group(2)
    if v in ('yes','no'): return v=='yes'
    if re.fullmatch(r'-?\d+',v): return int(v)
    if re.fullmatch(r'-?\d+\.\d+',v): return float(v)
    return v

def nested_id(block,key,typ=None):
    pat=re.escape(key)+r'=\{\s*id=(\d+)\s*type=(\d+)'
    m=re.search(pat,block,re.S)
    if not m:return None
    if typ is not None and int(m.group(2))!=typ:return None
    return {'id':int(m.group(1)),'type':int(m.group(2))}

def token_list_body(block,key):
    m=re.search(re.escape(key)+r'=\{([^{}]*)\}',block,re.S)
    if not m:return []
    return re.findall(r'"([^"]+)"|([^\s{}]+)',m.group(1))

def flatten_tokens(pairs): return [a or b for a,b in pairs if (a or b)]

def extract_military_lines(eng_text):
    rows=[]
    for block in assignment_blocks(eng_text,'military_lines'):
        lid=nested_id(block,'id',56); eq=nested_id(block,'equipment_variant_index',70)
        if not lid or not eq: continue
        mio=nested_id(block,'industrial_manufacturer',79)
        effm=re.search(r'factory_efficiencies=\{([^{}]*)\}',block,re.S)
        eff=[float(x) for x in re.findall(r'-?\d+(?:\.\d+)?',effm.group(1))] if effm else []
        rows.append({
          'line_id':lid['id'],'equipment_model_id':eq['id'],
          'active_factories':scalar(block,'active_factories'),
          'requested_factories':scalar(block,'requested_factories'),
          'queued_factories':scalar(block,'queued_factories') or 0,
          'industrial_manufacturer_numeric_id':mio['id'] if mio else None,
          'speed':scalar(block,'speed'),'cost':scalar(block,'cost'),'produced_progress':scalar(block,'produced'),
          'priority':scalar(block,'priority'),'factory_efficiencies':eff,
          'raw_block_sha256':hashlib.sha256(block.encode()).hexdigest(),'raw_serialized_block':block
        })
    rows.sort(key=lambda x:x['priority'])
    return rows

def extract_orgs(eng_json,eng_text):
    out=[]
    orgs=eng_json['production']['industrial_organisations']
    for name,j in orgs.items():
        blocks=named_blocks(eng_text,name)
        block=next((b for b in blocks if nested_id(b,'id',79) and nested_id(b,'id',79)['id']==j['id']['id']), blocks[0] if blocks else '')
        unlocked=re.findall(r'unlocked=\{\s*trait="([^"]+)"\s*\}',block,re.S)
        queued=re.findall(r'queued_trait=\{\s*trait="([^"]+)"\s*\}',block,re.S)
        apm=re.search(r'allowed_policies=\{([^{}]*)\}',block,re.S)
        allowed=re.findall(r'[A-Za-z0-9_\.:-]+',apm.group(1)) if apm else []
        out.append({
          'numeric_save_id':j['id']['id'],'source_organization_identity':name,
          'size':j.get('size'),'funds':j.get('funds'),'points':j.get('points'),'task_capacity':j.get('task_capacity'),
          'research_bonus':j.get('research_bonus'),'upgrades':j.get('upgrades'),
          'unlocked_traits':unlocked,'queued_traits_serialized':queued,'allowed_policies':allowed,
          'selected_policies':A('no distinct selected/active policy field is serialized in this organization block'),
          'initial_traits':A('no distinct initial-trait field is serialized in this organization block'),
          'inheritance_or_parent':A('no parent/inheritance field is serialized in this organization block'),
          'variables':j.get('variables'),'flags':j.get('flags'),
          'raw_block_sha256':hashlib.sha256(block.encode()).hexdigest(),'raw_serialized_block':block
        })
    return sorted(out,key=lambda x:x['numeric_save_id'])

def top_get(rem,key):
    vals=[]
    i=0
    while i<len(rem):
        x=rem[i]
        if isinstance(x,dict) and key in x: vals.append(x[key]); i+=1; continue
        if x==key and i+1<len(rem): vals.append(rem[i+1]); i+=2; continue
        i+=1
    return vals

def extract_character_blocks(full_text, ids):
    cm_blocks=named_blocks(full_text,'character_manager')
    cm=cm_blocks[0] if cm_blocks else ''
    result={}
    for block in assignment_blocks(cm,'character'):
        cid=nested_id(block,'id',73)
        if not cid or cid['id'] not in ids: continue
        leader_traits=[]
        for lb in assignment_blocks(block,'country_leader'):
            tm=re.search(r'traits=\{([^{}]*)\}',lb,re.S)
            if tm: leader_traits += re.findall(r'"([^"]+)"|([^\s{}]+)',tm.group(1))
        leader_traits=flatten_tokens(leader_traits)
        adv=[]
        for ab in assignment_blocks(block,'advisor'):
            tm=re.search(r'traits=\{([^{}]*)\}',ab,re.S)
            traits=flatten_tokens(re.findall(r'"([^"]+)"|([^\s{}]+)',tm.group(1))) if tm else []
            adv.append({'slot':scalar(ab,'slot'),'idea_token':scalar(ab,'idea_token'),'traits':traits,'raw_block_sha256':hashlib.sha256(ab.encode()).hexdigest()})
        result[cid['id']]={
          'numeric_character_id':cid['id'],'token':scalar(block,'token'),'template':scalar(block,'template'),'name':scalar(block,'name'),
          'country':scalar(block,'country'),'gender':scalar(block,'gender'),'country_leader_traits':leader_traits,
          'advisor_roles':adv,'raw_block_sha256':hashlib.sha256(block.encode()).hexdigest(),'raw_serialized_block':block
        }
    return result

def find_equipment_block(full_text, archetype, model_id):
    for block in named_blocks(full_text,archetype):
        ident=nested_id(block,'id',70)
        if ident and ident['id']==model_id:return block
    raise KeyError((archetype,model_id))

def parse_simple_map(block,key):
    m=re.search(re.escape(key)+r'=\{([^{}]*)\}',block,re.S)
    if not m:return None
    out={}
    for k,v in re.findall(r'(?m)^\s*([A-Za-z0-9_\.:-]+)=("[^"]*"|[^\s{}]+)',m.group(1)):
        vv=v.strip('"')
        if re.fullmatch(r'-?\d+',vv):vv=int(vv)
        elif re.fullmatch(r'-?\d+\.\d+',vv):vv=float(vv)
        out[k]=vv
    return out

def extract_models(full_text, importer_models, line_model_ids):
    out=[]
    for mid in line_model_ids:
        base=importer_models[str(mid)]
        arche=base['archetype']; block=find_equipment_block(full_text,arche,mid)
        pm=nested_id(block,'parent_id',70); dt=nested_id(block,'design_team',79)
        mm=re.search(r'modules=\{(.*?)\}',block,re.S)
        modules={}
        if mm:
            for k,a,b in re.findall(r'(?m)^\s*([A-Za-z0-9_]+)=(?:"([^"]*)"|([^\s{}]+))',mm.group(1)):
                modules[k]=a or b
        im=re.search(r'ideas=\{([^{}]*)\}',block,re.S)
        ideas=re.findall(r'[A-Za-z0-9_\.:-]+',im.group(1)) if im else []
        out.append({
          'numeric_model_id':mid,'archetype':arche,'creator':scalar(block,'creator'),'name':scalar(block,'name'),
          'position':scalar(block,'position'),'version':scalar(block,'version'),'parent_id':pm,
          'is_frame':scalar(block,'is_frame'),'origin':scalar(block,'origin'),'modules':modules,
          'ideas_serialized':ideas,'design_team_numeric_id':dt['id'] if dt else None,
          'design_team_bonus_serialized':parse_simple_map(block,'design_team_bonus'),
          'number_of_design_team_traits':scalar(block,'number_of_design_team_traits'),
          'raw_block_sha256':hashlib.sha256(block.encode()).hexdigest(),'raw_serialized_block':block
        })
    return out

def build(args):
    # hard gates
    if sha(args.raw)!=RAW_SHA: raise RuntimeError('STALE_ROOT_RAW_SHA_MISMATCH')
    if args.raw.stat().st_size!=47358122: raise RuntimeError('STALE_ROOT_RAW_BYTES_MISMATCH')
    if sha(args.decoder)!=DECODER_SHA or args.decoder.stat().st_size!=DECODER_BYTES: raise RuntimeError('DECODER_IDENTITY_MISMATCH')
    if args.archive and (sha(args.archive)!=ARCHIVE_SHA or args.archive.stat().st_size!=ARCHIVE_BYTES): raise RuntimeError('DECODER_ARCHIVE_IDENTITY_MISMATCH')
    if sha(args.melt)!=MELT_SHA or args.melt.stat().st_size!=MELT_BYTES: raise RuntimeError('MELT_IDENTITY_MISMATCH')
    obs=json.load(args.observation.open())
    if obs['raw']['sha256']!=RAW_SHA or obs['campaign']['source_melted_sha256']!=MELT_SHA: raise RuntimeError('PREDECESSOR_OBSERVATION_IDENTITY_MISMATCH')
    if args.verify_decode:
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)/'fresh.melt'
            cp=subprocess.run([str(args.decoder),'melt',str(args.raw),'--format','hoi4','--unknown-key','stringify','--out',str(out)],capture_output=True,text=True)
            if cp.returncode not in (0,1): raise RuntimeError('DECODER_EXIT')
            if sha(out)!=MELT_SHA or out.stat().st_size!=MELT_BYTES: raise RuntimeError('FRESH_DECODE_MISMATCH')
    eng_text=args.eng_extract.read_text(errors='replace')
    full_text=args.melt.read_text(errors='replace')
    eng_json=json.load(args.eng_json.open())['ENG']
    full_json=json.load(args.full_json.open())['remainder']
    lines=extract_military_lines(eng_text)
    if len(lines)!=15 or sum(x['active_factories'] for x in lines)!=50: raise RuntimeError('MILITARY_LINE_SET_INCOMPLETE')
    orgs=extract_orgs(eng_json,eng_text); org_by_id={x['numeric_save_id']:x for x in orgs}
    mids=sorted({x['industrial_manufacturer_numeric_id'] for x in lines})
    if len(mids)!=11 or any(x not in org_by_id for x in mids): raise RuntimeError('MIO_BINDING_INCOMPLETE')
    line_bind=[{'line_id':x['line_id'],'equipment_model_id':x['equipment_model_id'],'manufacturer_numeric_id':x['industrial_manufacturer_numeric_id'],'source_organization_identity':org_by_id[x['industrial_manufacturer_numeric_id']]['source_organization_identity']} for x in lines]
    tech=eng_json['technology']; politics=eng_json['politics']
    relevant=[k for k in tech['technologies'] if any(s in k.lower() for s in ['machine_tools','assembly','flexible','streamlined','dispersed'])]
    parties=politics['parties']; ruling=politics['ruling_party']; leader_refs=parties[ruling].get('country_leader',[])
    if isinstance(leader_refs,dict):leader_refs=[leader_refs]
    appointed=eng_json['characters'].get('appointed_advisors',[])
    char_ids={r['character']['id'] for r in leader_refs} | {r['character']['id'] for r in appointed}
    chars=extract_character_blocks(full_text,char_ids)
    states=top_get(full_json,'states')[0]
    eng_state_ids=[int(sid) for sid,s in states.items() if s.get('owner')=='ENG' or s.get('controller')=='ENG']
    dyn=[]; targeted=[]
    for sid in map(str,eng_state_ids):
        s=states[sid]
        if 'dynamic_modifier' in s: dyn.append({'state_id':int(sid),'owner':s.get('owner'),'controller':s.get('controller'),'dynamic_modifier':s['dynamic_modifier'],'variables':s.get('variables')})
        if 'active_targeted_modifier' in s: targeted.append({'state_id':int(sid),'owner':s.get('owner'),'controller':s.get('controller'),'active_targeted_modifier':s['active_targeted_modifier'],'variables':s.get('variables')})
    pb=top_get(full_json,'power_balance')[0]['power_balances']
    eng_pb=[x for x in pb if isinstance(x,dict) and ('ENG' in x.get('countries',[]) or str(x.get('template','')).startswith('ENG_'))]
    model_ids=[x['equipment_model_id'] for x in lines]
    models=extract_models(full_text,obs['receipt']['observed_state']['equipment_models'],model_ids)
    # factory evidence from accepted v0.90 freeze if supplied
    cap=None
    if args.v090_freeze:
        fr=json.load(args.v090_freeze.open())
        mb=next(x for x in fr['boundaries'] if x['key']=='midnight')
        if mb['raw']['sha256']!=RAW_SHA: raise RuntimeError('CAPACITY_EVIDENCE_ROOT_MISMATCH')
        cap=mb['capacity_observation']
    subjects=[]
    for tag,rel in eng_json['diplomacy']['active_relations'].items():
        if isinstance(rel,dict) and 'puppet' in rel: subjects.append({'subject_tag':tag,**rel['puppet']})
    # unknown raw fields
    unknown_country={k:v for k,v in eng_json.items() if k.startswith('__unknown_')}
    receipt=obs['receipt']
    snap={
      'schema':'V090_ENG_1940_03_08_24_PRETURN_MODIFIER_STATE_V1','version':'1.0.0',
      'classification_policy':['OBSERVED EXACT AND COMPLETE','OBSERVED EXACT BUT PARTIAL','PRESENT BUT SEMANTICS UNRESOLVED','NOT REPRESENTED / FAIL-CLOSED'],
      'identity':{
        'raw_save':{'filename':args.raw.name,'bytes':args.raw.stat().st_size,'sha256':RAW_SHA,'magic':'HOI4bin5'},
        'melt':{'bytes':MELT_BYTES,'sha256':MELT_SHA},
        'decoder':{'name':'rakaly','version':'0.8.19','executable_bytes':DECODER_BYTES,'executable_sha256':DECODER_SHA,'archive_name':'rakaly-0.8.19-x86_64-unknown-linux-musl.tar.gz','archive_bytes':ARCHIVE_BYTES,'archive_sha256':ARCHIVE_SHA},
        'predecessor_receipt_fingerprint':receipt['fingerprint'],
        'current_reimport_receipt_fingerprint':args.current_receipt,
        'certified_v089_root_fingerprint':ROOT_FP,'certified_v089_root_canonical_sha256':ROOT_CANON,'certified_v089_acceptance':ACCEPTANCE,
        'campaign_fingerprint':obs['campaign']['campaign_fingerprint'],'clock':{'raw_label':CLOCK,'normalized_timestamp':'1940-03-08T23:00:00','source_hour':24},
        'dlc_identity':obs['campaign']['dlcs'],'game_version':obs['campaign']['version']
      },
      'technology':{
        'classification':'OBSERVED EXACT AND COMPLETE','completed_technologies':P(tech['technologies'],'ENG.technology.technologies'),
        'completed_count':len(tech['technologies']),'active_projects':P(tech['slots'],'ENG.technology.slots'),
        'active_count':len(tech['slots']),'limited_use_bonus':P(tech.get('limited_use_bonus'),'ENG.technology.limited_use_bonus'),
        'industry_relevant_serialized_ids':P(relevant,'derived filter over complete serialized technology IDs; no modifier arithmetic')
      },
      'ideas_laws_national_spirits':{
        'classification':'OBSERVED EXACT BUT PARTIAL','active_idea_ids':P(politics['ideas'],'ENG.politics.ideas','complete serialized active idea list; save does not subtype these IDs here as law vs spirit'),
        'active_idea_count':len(politics['ideas']),'timed_idea_instances':P([politics['timed_idea']] if politics.get('timed_idea') else [],'ENG.politics.timed_idea'),
        'subtype_mapping':A('law/national-spirit/advisor subtype is not separately serialized in the active ideas list; this extractor does not infer it from source')
      },
      'leaders_advisers_traits':{
        'classification':'OBSERVED EXACT BUT PARTIAL','ruling_party':P(ruling,'ENG.politics.ruling_party'),
        'serialized_ruling_party_leader_refs':P(leader_refs,f'ENG.politics.parties.{ruling}.country_leader'),
        'active_country_leader':U(leader_refs[0] if leader_refs else None,'the save serializes an ordered list of country_leader references under the ruling party but no separate active-leader pointer in the extracted country block; first-list semantics are not promoted here'),
        'appointed_advisors':P(appointed,'ENG.characters.appointed_advisors'),
        'referenced_character_records':P([chars[i] for i in sorted(chars)],'global character_manager records referenced by ruling party/advisors')
      },
      'dynamic_conditional_state':{
        'classification':'PRESENT BUT SEMANTICS UNRESOLVED','country_dynamic_modifier':A('no country-level dynamic_modifier assignment is serialized in the complete ENG country block','ENG'),
        'eng_owned_or_controlled_state_ids':P(sorted(eng_state_ids),'global states filtered by owner/controller=ENG'),
        'state_dynamic_modifiers':P(dyn,'global states[*].dynamic_modifier'),'state_active_targeted_modifiers':U(targeted,'active_targeted_modifier structures are serialized exactly; this extraction does not interpret their modifier applicability'),
        'country_variables':P(eng_json.get('variables'),'ENG.variables'),'country_flags':P(eng_json.get('flags'),'ENG.flags'),
        'decision_status':P(eng_json.get('decision_status'),'ENG.decision_status'),'focus_state':P(eng_json.get('focus'),'ENG.focus'),
        'balance_of_power': A('no ENG-associated power-balance entry is serialized in the global power_balance set') if not eng_pb else P(eng_pb,'global power_balance'),
        'history_queue':P(eng_json.get('history'),'ENG.history')
      },
      'difficulty_rules_dlc':{
        'classification':'OBSERVED EXACT AND COMPLETE','difficulty':P(top_get(full_json,'difficulty')[0],'global difficulty'),
        'gameplaysettings':P(top_get(full_json,'gameplaysettings')[0],'global gameplaysettings'),
        'difficulty_settings':P(top_get(full_json,'difficulty_settings')[0],'global difficulty_settings','empty is preserved as PRESENT_EMPTY, not ABSENT'),
        'game_rules':P(top_get(full_json,'game_rules')[0],'global game_rules','empty is preserved as PRESENT_EMPTY, not inferred defaults'),
        'tutorial':P(top_get(full_json,'tutorial')[0],'global tutorial'),'dlcs':P(obs['campaign']['dlcs'],'campaign dlcs bitset'),
        'achievement_ids':P(top_get(full_json,'achievement')[0],'global achievement')
      },
      'mio_industrial_manufacturer_state':{
        'classification':'OBSERVED EXACT BUT PARTIAL','organization_count':len(orgs),'all_serialized_organizations':P(orgs,'ENG.production.industrial_organisations'),
        'distinct_line_manufacturer_numeric_ids':P(mids,'15 military production line industrial_manufacturer ids'),'distinct_line_manufacturer_count':len(mids),
        'line_to_manufacturer_binding':P(line_bind,'ENG.production.military_lines[*].industrial_manufacturer'),
        'production_policy_catalog':P(eng_json['production'].get('policies'),'ENG.production.policies','serialized policy definitions/cost/cooldown; not evidence of selection')
      },
      'equipment_registry':{
        'classification':'OBSERVED EXACT AND COMPLETE','line_model_count':len(models),'models':P(models,'global equipment model registry blocks referenced by 15 military lines')
      },
      'factory_country_supporting_state':{
        'classification':'OBSERVED EXACT BUT PARTIAL','factory_capacity_observation':P(cap,'accepted existing v0.90 evidence freeze / midnight boundary') if cap else A('capacity freeze not supplied'),
        'subjects_and_autonomy':P(sorted(subjects,key=lambda x:x['subject_tag']),'ENG.diplomacy.active_relations[*].puppet'),
        'subject_resource_transfer':P(eng_json.get('resources',{}).get('transfer_overlord_subject'),'ENG.resources.transfer_overlord_subject'),
        'occupation_status':P(eng_json.get('occupation_status'),'ENG.occupation_status')
      },
      'production_lines_observational_support':{
        'classification':'OBSERVED EXACT AND COMPLETE','military_lines':P(lines,'ENG.production.military_lines repeated serialized blocks')
      },
      'unresolved_unmapped_raw_fields':{
        'classification':'PRESENT BUT SEMANTICS UNRESOLVED','country_unknown_token_fields':P(unknown_country,'ENG keys beginning __unknown_'),
        'decoder_unknown_tokens':P(receipt.get('unknown_tokens'),'receipt.unknown_tokens'),
        'unsupported_material_paths':P(receipt.get('unsupported_material_paths'),'receipt.unsupported_material_paths'),
        'country_raw_extract':{'presence':'PRESENT_BY_HASH','bytes':args.eng_extract.stat().st_size,'sha256':sha(args.eng_extract),'note':'full exact ENG serialized extract retained externally as provenance; relevant raw sub-blocks are embedded above'},
        'full_melt':{'presence':'PRESENT_BY_HASH','bytes':MELT_BYTES,'sha256':MELT_SHA}
      }
    }
    fp_payload={k:v for k,v in snap.items() if k!='snapshot_fingerprint'}
    snap['snapshot_fingerprint']='v090preturn-'+canon_sha(fp_payload)[:48]
    snap['canonical_snapshot_sha256']=canon_sha(fp_payload)
    return snap

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--raw',type=Path,required=True);ap.add_argument('--melt',type=Path,required=True);ap.add_argument('--decoder',type=Path,required=True);ap.add_argument('--archive',type=Path)
    ap.add_argument('--observation',type=Path,required=True);ap.add_argument('--eng-extract',type=Path,required=True);ap.add_argument('--eng-json',type=Path,required=True);ap.add_argument('--full-json',type=Path,required=True)
    ap.add_argument('--v090-freeze',type=Path);ap.add_argument('--current-receipt',default='ironmansaveimport-9c5374bfe36b718bed907d67');ap.add_argument('--verify-decode',action='store_true');ap.add_argument('--output',type=Path,required=True)
    a=ap.parse_args(); s=build(a); a.output.write_text(json.dumps(s,indent=2,sort_keys=True,ensure_ascii=False)+'\n');print(s['snapshot_fingerprint']);print(a.output)
if __name__=='__main__':main()
