from __future__ import annotations
from copy import deepcopy
import re
from typing import Any
from .errors import InvalidProfile

_FILTER = re.compile(r'^\$\.(?P<collection>[A-Za-z0-9_-]+)\[\?\(@\.(?P<field>[A-Za-z0-9_-]+)\s*(?P<op>==|contains)\s*"(?P<value>[^"]*)"\)\]$')

def select(document: Any, selector: str) -> Any:
    if selector == "$": return deepcopy(document)
    m = _FILTER.match(selector)
    if m:
        if not isinstance(document, dict) or not isinstance(document.get(m['collection']), list):
            raise InvalidProfile(f"selector collection missing: {selector}")
        out=[]
        for item in document[m['collection']]:
            if not isinstance(item, dict): continue
            actual=item.get(m['field'])
            ok = actual == m['value'] if m['op']=='==' else (m['value'] in actual if isinstance(actual,(list,str)) else False)
            if ok: out.append(deepcopy(item))
        return out
    if not selector.startswith("$."): raise InvalidProfile(f"unsupported selector: {selector}")
    tokens=selector[2:].split('.')
    cur=document
    for i,tok in enumerate(tokens):
        wildcard=tok.endswith('[*]')
        key=tok[:-3] if wildcard else tok
        if not isinstance(cur, dict) or key not in cur: raise InvalidProfile(f"missing selector field {key}: {selector}")
        cur=cur[key]
        if wildcard:
            if not isinstance(cur,list): raise InvalidProfile(f"selector expects list: {selector}")
            rest=tokens[i+1:]
            if not rest: return deepcopy(cur)
            vals=[]
            sub='$.'+'.'.join(rest)
            for item in cur:
                vals.append(select(item, sub))
            return vals
    return deepcopy(cur)
