"""Export a read-only index of combat presentation calls made by the retail assembly."""
import csv
from pathlib import Path
import dnfile
from dncil.cil.body.reader import read_method_body_from_bytes
root=Path(__file__).resolve().parents[1]
dll=root.parent/'Our Adventuring Guild_Data/Managed/Assembly-CSharp.dll'
pe=dnfile.dnPE(str(dll),clr_lazy_load=True)
types=pe.net.mdtables.TypeDef
owner={id(m.row):str(t.TypeName) for t in types for m in t.MethodList}
names={'TriggerDeath','TriggerDeathEffects','Dissolve','PlayHitAnimation','PlayHitAnimationQuestMap','PlayDodgeAnimation','PlayBlockAnimation','PlaySkillMainAnimation','StartSkillAnimation','PlayAnimation','ResetCharacter'}
def target(token):
    row=pe.net.mdtables.tables[token>>24].get_with_row_index(token&0xffffff)
    if not hasattr(row,'Name'):return ''
    parent=getattr(getattr(row,'Class',None),'row',None)
    return owner.get(id(row),str(getattr(parent,'TypeName','')))+'.'+str(row.Name)
with (root/'Handoff/combat-runtime.csv').open('w',newline='',encoding='utf-8-sig') as fp:
    w=csv.writer(fp);w.writerow(['class','method','offset','instruction','symbol'])
    for t in types:
        cname=str(t.TypeName)
        for m in t.MethodList:
            name=str(m.row.Name)
            if not ((cname in ('BattleCharacter','AdventurerFigure') and name in names) or
                    (name=='MoveNext' and any(('<'+s+'>') in cname for s in names))):continue
            body=read_method_body_from_bytes(pe.get_data(m.row.Rva,65536))
            for op in body.instructions:
                code=op.opcode.name
                if code not in ('call','callvirt','ldstr','ldftn','newobj'):continue
                v=op.operand.value
                symbol=str(pe.net.user_strings.get(v&0xffffff)) if code=='ldstr' else target(v)
                if symbol:w.writerow((cname,name,hex(op.offset),code,symbol))
