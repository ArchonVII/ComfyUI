"""Validated native model controls; no GPU imports in the web service."""
import math
DEFAULT = 'chatterbox-turbo'
NATIVE_TAGS = frozenset(('laugh','chuckle','sigh','gasp','cough','clear throat','groan','sniff','shush','angry','fear','surprised','whispering','advertisement','dramatic','narration','crying','happy','sarcastic'))
LANGUAGES = dict(zip(('Arabic','Danish','German','Greek','English','Spanish','Finnish','French','Hebrew','Hindi','Italian','Japanese','Korean','Malay','Dutch','Norwegian','Polish','Portuguese','Russian','Swedish','Swahili','Turkish','Chinese'), ('ar','da','de','el','en','es','fi','fr','he','hi','it','ja','ko','ms','nl','no','pl','pt','ru','sv','sw','tr','zh')))
DEFAULTS = {'temperature':.8,'repetition_penalty':1.2,'top_p':.95,'top_k':1000,'norm_loudness':True}
LIMITS = {'temperature':(.05,2),'repetition_penalty':(1,3),'top_p':(.01,1),'top_k':(1,5000),'min_p':(0,1),'exaggeration':(0,2),'cfg_weight':(0,1)}
ENGINES = ('chatterbox-turbo','chatterbox','chatterbox-multilingual','chatterbox-vc','qwen')


def settings(data):
    engine = data.get('engine') or DEFAULT
    if engine not in ENGINES:
        raise ValueError('Choose one of the available voice tools.')
    language = data.get('language') or 'English'
    if engine in ('chatterbox-turbo','chatterbox') and language not in ('English','Auto'):
        raise ValueError('This Chatterbox model speaks English. Choose Chatterbox Multilingual or Qwen for other languages.')
    if engine == 'chatterbox-multilingual' and language not in LANGUAGES:
        raise ValueError('Choose one of the 23 supported Chatterbox languages.')
    defaults = DEFAULTS.copy() if engine == 'chatterbox-turbo' else dict(temperature=.8,repetition_penalty=2.0 if engine=='chatterbox-multilingual' else 1.2,top_p=1.,min_p=.05,exaggeration=.5,cfg_weight=.5)
    if engine in ('qwen','chatterbox-vc'):
        defaults = {}
    supplied = data.get('native', {})
    if not isinstance(supplied,dict) or any(k not in defaults for k in supplied):
        raise ValueError('These native controls are not supported by the selected model.')
    native = defaults | supplied
    for key,value in native.items():
        if key=='norm_loudness':
            if not isinstance(value,bool):
                raise ValueError('Reference loudness normalization must be on or off.')
            continue
        try:
            value=float(value)
        except (ValueError,TypeError):
            raise ValueError(f'{key} needs a number.') from None
        low,high=LIMITS[key]
        if not math.isfinite(value) or not low<=value<=high or (key=='top_k' and value!=int(value)):
            raise ValueError(f'{key} must be between {low} and {high}.')
        native[key]=int(value) if key=='top_k' else value
    seed=data.get('seed')
    if seed not in (None,''):
        try:
            number=float(seed)
            if not math.isfinite(number) or not 0<=number<2**31 or number!=int(number):
                raise ValueError()
            seed=int(number)
        except (ValueError,TypeError,OverflowError):
            raise ValueError('Seed must be a whole number from 0 to 2147483647, or blank for a new take.') from None
    else:
        seed=None
    return dict(engine=engine,language=language,language_id=LANGUAGES.get(language),native=native,seed=seed)


def validate_reference(engine,duration):
    if engine=='chatterbox-turbo' and duration<=5:
        raise ValueError('Chatterbox Turbo needs more than 5 seconds of reference speech. Save a 6–15 second performance in Voice Library, or choose Chatterbox Original or Qwen for this shorter sample.')
