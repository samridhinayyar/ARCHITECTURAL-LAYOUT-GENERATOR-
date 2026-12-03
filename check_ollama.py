"""Run against your installed local model. No customer data or external requests."""
import json,sys
from ai_assistant import call_model,provider_info,AssistantError

def main():
    info=provider_info()
    if info['provider']!='ollama' or not info['configured']:
        sys.exit('Set ARCH_AI_PROVIDER=ollama and OLLAMA_MODEL=qwen2.5:7b first.')
    try:
        raw=call_model(info,'Return JSON only: {"ready": true}.',[{'role':'user','content':'Return the requested readiness JSON.'}])
        if json.loads(raw).get('ready') is not True: raise ValueError('unexpected model response')
    except (AssistantError,ValueError,KeyError,AttributeError,TypeError):
        sys.exit('Live inference test failed. Open Ollama, check the model, and retry.')
    print('Live local Ollama inference verified:',info['model'])
if __name__=='__main__': main()
