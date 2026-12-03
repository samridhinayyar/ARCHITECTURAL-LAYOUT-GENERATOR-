"""Conservative explicit brief checks. Not a general natural-language parser."""
import re

_NUMBERS={'one':1,'two':2,'three':3,'four':4,'five':5,'six':6}
_N=r'(?:\d+|one|two|three|four|five|six)'

def integer(s):
    return _NUMBERS[s] if s in _NUMBERS else int(s)

def explicit_constraints(message):
    t=message.lower().replace('–','-').replace('−','-')
    changes={}; warnings=[]
    def unique(key,values):
        values=list(dict.fromkeys(values))
        if len(values)==1: changes[key]=values[0]
        elif len(values)>1: warnings.append(f'Conflicting explicit {key}: {values}. Confirm in the form.')
    # Require a dimension pair with a unit, and do not mistake room dimensions for plot dimensions.
    pairs=list(re.finditer(r'(\d+(?:\.\d+)?)\s*(ft|feet|m|metres?|meters?)?\s*[x×]\s*(\d+(?:\.\d+)?)\s*(ft|feet|m|metres?|meters?)\b',t))
    plot_pairs=[]
    for m in pairs:
        context=t[max(0,m.start()-30):m.start()]+' '+t[m.end():m.end()+25]
        if re.search(r'\b(?:bedroom|bathroom|kitchen|living|balcony|room)\b',context) and not re.search(r'\b(?:plot|site|land)\b',context): continue
        if not re.search(r'\b(?:plot|site|land|builder[- ]floor)\b',context): continue
        unit=lambda u:304.8 if u in ('ft','feet') else 1000
        plot_pairs.append((round(float(m[1])*unit(m[2] or m[4])),round(float(m[3])*unit(m[4]))))
    if len(set(plot_pairs))==1:
        changes['plot_width_mm'],changes['plot_depth_mm']=plot_pairs[0]
    elif len(set(plot_pairs))>1: warnings.append('Multiple plot dimension pairs; confirm width and depth manually.')
    for key,pattern in [('bedrooms_per_unit',rf'\b({_N})\s*[- ]?\s*bhk\b'),('floors',rf'\b({_N})\s*[- ]?\s*(?:residential\s+)?(?:floors?|storeys?|stories)\b'),('units_per_floor',rf'\b({_N})\s+(?:units?|homes?|residences?|apartments?)\s*(?:per|/)\s*floor\b'),('alternatives',rf'\b({_N})\s+(?:valid\s+)?(?:alternatives?|layout options?)\b')]:
        unique(key,[integer(m[1]) for m in re.finditer(pattern,t)])
    if re.search(r'\b(?:builder[- ]floor|independent floor)\b',t) and not re.search(r'\b(?:villa|duplex|triplex|penthouse|townhouse|simplex)\b',t):
        changes['property_type']='builder_floor'; changes.setdefault('units_per_floor',1)
    if re.search(r'\b(?:compact\s+)?corner[- ]core\b',t) and not re.search(r'\b(?:compare|versus|vs\.?|without|not|avoid|no)\b',t): changes['layout_strategy']='corner_core'
    # Only explicit feature instructions; mere mention may be a question or comparison.
    for key,term in [('lift','lift|elevator'),('stairs','stairs|staircase'),('shaft','shaft'),('garage','garage'),('lawn','lawn|garden')]:
        no=bool(re.search(r'\b(?:no|without|exclude|forbid)\s+(?:a\s+)?(?:'+term+r')\b',t))
        yes=bool(re.search(r'\b(?:required|include|with|need|requires?)\s+(?:a\s+)?(?:'+term+r')\b|\b(?:'+term+r')\s+(?:required|mandatory)\b',t))
        if no and yes: warnings.append(f'Conflicting {key} instructions; review form.')
        elif no or yes: changes[key]='forbidden' if no else 'required'
    stilt=bool(re.search(r'\bstilt\b|\bbasement\s+parking\b',t))
    if not stilt:
        unique('parking_spaces',[integer(m[1]) for m in re.finditer(rf'\b({_N})\s+(?:open\s+)?(?:parking spaces|car spaces)\b',t)])
    for key,term in [('home_office','home office|study room'),('puja_room','puja room|pooja room|prayer room|puja|pooja'),('family_lounge','family lounge'),('servant_suite','servant room|servant suite|servant quarters'),('private_terrace','private terrace|roof terrace'),('swimming_pool','swimming pool|outdoor pool')]:
        match=re.search(r'\b(?:'+term+r')\b',t)
        if not match: continue
        prefix=t[max(0,match.start()-18):match.start()]
        neg=bool(re.search(r'\b(?:no|without|exclude|remove)\s+(?:a |the )?$',prefix))
        changes[key]='forbidden' if neg else 'required'
    for pattern,warning in [(r'\bstilt\b|\bbasement\s+parking\b','Stilt/basement parking is not generated; open parking is a different feature.'),(r'\bcourtyard\b','Courtyard planning is not implemented.'),(r'\b(?:l-shaped|irregular plot|non.rectangular)\b','Non-rectangular plot geometry is not implemented.')]:
        if re.search(pattern,t): warnings.append(warning)
    if changes.get('swimming_pool')=='required': warnings.append('Swimming pool is a schematic 5 x 3 m outdoor site allowance, not a designed pool or structural calculation.')
    customer={}
    directions=list(dict.fromkeys(m[1].title() for m in re.finditer(r'\b(north-east|north-west|south-east|south-west|north|south|east|west)[- ]facing\b',t)))
    if len(directions)==1: customer['facing']=directions[0];warnings.append('Facing is customer metadata, not surveyed drawing north. Set drawing north in Vastu audit before interpreting directions.')
    elif len(directions)>1: warnings.append('Multiple facing directions mentioned; confirm manually.')
    roads=[float(m[1]) for m in re.finditer(r'\b(\d+(?:\.\d+)?)\s*[- ]?\s*(?:ft|feet|foot)\s+(?:wide\s+)?road\b',t)]
    if len(set(roads))==1: customer['road_width_ft']=roads[0]
    return changes,customer,warnings,stilt
