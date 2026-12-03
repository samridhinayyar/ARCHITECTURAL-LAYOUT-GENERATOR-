"""Optional local-first architectural assistant. Never executes model output."""
import json
import os
from pathlib import Path
from typing import Literal
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.error import URLError, HTTPError
from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from layout_engine import PropertyRequest
from brief_constraints import explicit_constraints

load_dotenv(Path(__file__).resolve().parent / '.env')

class AssistantError(ValueError):
    pass

class Turn(BaseModel):
    model_config = ConfigDict(extra='forbid')
    role: Literal['user','assistant']
    content: str = Field(min_length=1, max_length=4000)

class AssistantRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    message: str = Field(min_length=2, max_length=4000)
    mode: Literal['ask','interpret'] = 'ask'
    current: dict
    history: list[Turn] = Field(default_factory=list, max_length=6)
    allow_cloud: bool = False
    customer: dict = Field(default_factory=dict)

class ModelReply(BaseModel):
    model_config = ConfigDict(extra='forbid')
    answer: str = Field(min_length=1, max_length=6000)
    changes: dict = Field(default_factory=dict)
    customer_changes: dict = Field(default_factory=dict)
    unresolved: list[str] = Field(default_factory=list, max_length=20)

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def provider_info():
    provider = os.getenv('ARCH_AI_PROVIDER','disabled').strip().lower()
    if provider not in ('ollama','openai'):
        return {'provider':'disabled','configured':False,'model':None}
    model = os.getenv('OLLAMA_MODEL','qwen2.5:7b') if provider=='ollama' else os.getenv('OPENAI_MODEL','gpt-4o-mini')
    # Restrict local option to downloaded models, not Ollama cloud tags.
    configured = bool(model.strip()) and (not model.lower().endswith('cloud') if provider=='ollama' else bool(os.getenv('OPENAI_API_KEY','').strip()))
    return {'provider':provider,'configured':configured,'model':model}

def post_json(url,payload,headers=None,local=False):
    # Fixed destinations, no redirects, no client-provided URLs. Local calls bypass proxies.
    opener=build_opener(ProxyHandler({}),NoRedirect()) if local else build_opener(NoRedirect())
    req=Request(url,data=json.dumps(payload).encode(),headers={'Content-Type':'application/json',**(headers or {})},method='POST')
    try:
        with opener.open(req,timeout=120 if local else 60) as response:
            raw=response.read(512001)
        if len(raw)>512000: raise AssistantError('AI response exceeded size limit.')
        return json.loads(raw)
    except HTTPError as exc:
        raise AssistantError(f'AI provider returned HTTP {exc.code}. Check model installation or API configuration.') from None
    except (URLError,TimeoutError,OSError,ValueError) as exc:
        if isinstance(exc,AssistantError): raise
        raise AssistantError('AI provider unavailable or invalid response. Check local service or API settings.') from None

def call_model(info,system,messages,*,response_schema=None):
    if info['provider']=='ollama':
        result=post_json('http://127.0.0.1:11434/api/chat',{'model':info['model'],'messages':[{'role':'system','content':system},*messages],'stream':False,'format':response_schema if response_schema is not None else 'json','options':{'temperature':0,'num_predict':1800,'num_ctx':8192}},local=True)
        if result.get('done_reason')=='length': raise AssistantError('AI response was truncated. Try a shorter question.')
        return result['message']['content']
    result=post_json('https://api.openai.com/v1/responses',{'model':info['model'],'instructions':system,'input':messages,'text':{'format':{'type':'json_object'}},'max_output_tokens':1800,'store':False},headers={'Authorization':'Bearer '+os.environ['OPENAI_API_KEY']})
    if result.get('status')!='completed': raise AssistantError('OpenAI response incomplete.')
    return ''.join(c['text'] for item in result.get('output',[]) if item.get('type')=='message' for c in item.get('content',[]) if c.get('type')=='output_text')

EDITABLE=set(PropertyRequest.model_fields)-{'seed','north_angle_degrees','concept_margin_mm'}

def response_schema(mode):
    """Constrain the wire response to the actual editable form fields."""
    from security import Customer
    def partial(model,allowed):
        props=model.model_json_schema()['properties']
        return {'type':'object','properties':{
            k:{a:b for a,b in props[k].items() if a not in ('default','title')}
            for k in sorted(allowed) if mode=='interpret'
        },'additionalProperties':False}
    return {'type':'object','properties':{
        'answer':{'type':'string','minLength':1,'maxLength':6000},
        'changes':partial(PropertyRequest,EDITABLE),
        'customer_changes':partial(Customer,set(Customer.model_fields)-{'notes'}),
        'unresolved':{'type':'array','items':{'type':'string','maxLength':500},'maxItems':20}
    },'required':['answer','changes','customer_changes','unresolved'],'additionalProperties':False}


def validate_reply(raw,req,current,customer,customer_keys):
    from security import Customer
    reply=ModelReply.model_validate_json(raw,strict=True)
    if any(len(s)>500 for s in reply.unresolved): raise ValueError('Unresolved items must be at most 500 characters.')
    if set(reply.changes)-EDITABLE: raise ValueError('Unsupported layout field. Only use allowed editable keys.')
    if set(reply.customer_changes)-customer_keys: raise ValueError('Unsupported customer field. Only use allowed editable keys.')
    if req.mode=='ask' and (reply.changes or reply.customer_changes): raise ValueError('Ask mode requires empty change objects.')
    customer_proposal=Customer.model_validate({**customer,**reply.customer_changes},strict=True).model_dump() if req.mode=='interpret' and reply.customer_changes else None
    proposal=PropertyRequest.model_validate({**current,**reply.changes},strict=True).model_dump() if req.mode=='interpret' and reply.changes else None
    return reply,proposal,customer_proposal


def validation_hint(exc):
    # Do not echo untrusted model text or user data into error messages.
    if isinstance(exc,ValidationError):
        known=set(PropertyRequest.model_fields)|{'city','state','country','locality','road_width_ft','facing','purpose','answer','changes','customer_changes','unresolved'}
        labels=[]
        for e in exc.errors(include_input=False,include_context=False,include_url=False)[:5]:
            field=next((str(x) for x in e['loc'] if isinstance(x,str) and x in known),'response or combined property programme')
            kind=e['type']
            label=f'{field}: {kind.replace("_"," ")}'
            if label not in labels: labels.append(label)
        return '; '.join(labels)
    # Only display fixed messages raised by validate_reply, not arbitrary exception text.
    if type(exc) is ValueError and str(exc) in (
        'Unresolved items must be at most 500 characters.',
        'Unsupported layout field. Only use allowed editable keys.',
        'Unsupported customer field. Only use allowed editable keys.',
        'Ask mode requires empty change objects.'):
        return str(exc)
    return 'Response did not match the expected JSON structure.'


def respond(req:AssistantRequest):
    info=provider_info()
    if not info['configured']: raise AssistantError('AI not configured. Set ARCH_AI_PROVIDER in .env. The offline brief parser still works.')
    if info['provider']=='openai' and not req.allow_cloud: raise AssistantError('Explicit cloud consent is required before sending your brief and form values to OpenAI.')
    try:
        if set(req.current)-set(PropertyRequest.model_fields): raise ValueError('Unexpected form field')
        current=PropertyRequest.model_validate(req.current,strict=True).model_dump()
    except (ValidationError,ValueError): raise AssistantError('Review current property form: invalid or unsupported values.') from None
    from security import Customer
    try:
        customer=Customer.model_validate(req.customer,strict=True).model_dump()
    except ValidationError: raise AssistantError('Review customer and location fields.') from None
    customer_keys=set(Customer.model_fields)-{'notes'}
    schema=response_schema(req.mode)
    system=('You are a schematic architecture assistant for an Indian residential planning application. '
        'Return ONLY a JSON object matching the response schema. '
        'Always include answer, changes, customer_changes and unresolved. '
        'In ask mode use empty change objects. In interpret mode include ONLY explicitly requested or clearly inferable changes. Omit every unspecified field; do not fill defaults or nulls. '
        'Use exact enum strings and numeric JSON values: floors is an integer, lift and stairs are auto, required or forbidden, not booleans. '
        'Convert explicit feet to millimetres (304.8 mm per foot) and round to integer millimetres. For example 45 x 60 ft means 13716 x 18288 mm. '
        'For 3 BHK use bedrooms_per_unit: 3; independent builder floor means property_type: builder_floor. '
        'For location and road width use customer_changes, not changes. Facing is not drawing north. '
        'Distinguish residential floors from stilt parking. Never convert stilt parking into open parking or drop unsupported requirements silently. '
        'List unsupported requirements and ambiguities in unresolved. Attached bathrooms, private balconies and dressing are built into the suite engine, not editable fields. '
        'Stilt/basement parking, full MEP, courtyard and arbitrary polygon generation are not implemented. Home office, puja room, family lounge, servant suite, private terrace and outdoor pool allowance have editable feature flags (auto, required, forbidden). A terrace is top-floor only; the pool is a schematic 5 x 3 m site allowance, not an engineered swimming pool. Required features may make a plot infeasible. '
        'Do not invent legal FAR, setbacks, approval, engineering safety, or market rates. Do not claim to have generated or inspected a layout. '
        'Do not treat concept margins as statutory setbacks. Current values are not verified facts. '
        'Never change seed, north angle, concept margin or notes. '
        'Response schema: '+json.dumps(schema,separators=(',',':')))
    messages=[t.model_dump() for t in req.history]+[{'role':'user','content':json.dumps({'mode':req.mode,'current_form':current,'customer':{k:v for k,v in customer.items() if k!='notes'},'message':req.message},ensure_ascii=False)}]
    # One bounded retry for local validation failures, never for network/provider failures.
    # Cloud calls are not repeated automatically, avoiding unexpected extra charges.
    attempts=2 if info['provider']=='ollama' else 1
    hint=''
    for attempt in range(attempts):
        try:
            instructions=system if attempt==0 else system+' Previous response failed validation: '+hint+'. Produce a corrected response using only supported fields and types. Put unsupported requests in unresolved.'
            raw=call_model(info,instructions,messages,response_schema=schema)
            reply,proposal,customer_proposal=validate_reply(raw,req,current,customer,customer_keys)
            break
        except AssistantError: raise
        except (ValueError,TypeError,KeyError,AttributeError) as exc:
            hint=validation_hint(exc)
            if attempt==attempts-1:
                raise AssistantError('AI returned invalid or unsupported requirements ('+hint+'). No form changes applied. Try a shorter brief or use the offline Text brief interpretation / manual controls.') from None
    verified={}
    if req.mode=='interpret':
        explicit,customer_explicit,warnings,stilt=explicit_constraints(req.message)
        # A model's valid JSON can still contain the wrong dimensions or counts.
        # Only use conservative literal matches; everything remains subject to review.
        for key,value in explicit.items():
            if key in reply.changes and reply.changes[key]!=value:
                warnings.append(f'AI suggestion for {key} differed from the explicit brief; literal value used.')
            reply.changes[key]=value
        reply.customer_changes.update(customer_explicit)
        if stilt and 'parking_spaces' in reply.changes:
            reply.changes.pop('parking_spaces')
            warnings.append('AI open-parking suggestion removed because stilt parking was requested. Existing open-parking form value is unchanged; review it.')
        try:
            proposal=PropertyRequest.model_validate({**current,**reply.changes},strict=True).model_dump() if reply.changes else None
            customer_proposal=Customer.model_validate({**customer,**reply.customer_changes},strict=True).model_dump() if reply.customer_changes else None
        except ValidationError as exc:
            raise AssistantError('Explicit brief conflicts with supported parameters ('+validation_hint(exc)+'). No changes applied. Review the form.') from None
        reply.unresolved=list(dict.fromkeys([*reply.unresolved,*warnings]))
        verified=explicit
    return {'provider':info['provider'],'model':info['model'],'answer':reply.answer,'changes':reply.changes,'proposal':proposal,'customer_changes':reply.customer_changes,'customer_proposal':customer_proposal,'unresolved':reply.unresolved,'explicit_checks':verified,'disclaimer':'AI suggestions only. The structured proposal takes precedence over AI prose. Review every requirement and unresolved item before generating; no regulatory or engineering certification.'}
