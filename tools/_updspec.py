import json
from pathlib import Path
p = Path('F:/dsh-tmp/guildwork/spec/characters.json')
spec = json.loads(p.read_text())
spec['_style'] = {
  'quality': 'masterpiece, best quality',
  'style': 'anime style, cel shading, clean lineart, detailed eyes',
  'negative': ('lowres, bad anatomy, bad hands, bad face, text, watermark, signature, multiple views, '
               'extra limbs, cropped, sitting, lying, indoors, scenery, detailed background, blurry, '
               '3d, realistic, photorealistic, two people'),
  'background': 'simple background, white background'
}
spec['characters']['Fiola']['framing'] = 'full body, standing, facing viewer'
spec['characters']['Fiola']['prompt'] = ('1girl, long straight blonde hair, round glasses, white blouse, '
    'brown leather corset, long grey skirt')
p.write_text(json.dumps(spec, indent=1, ensure_ascii=False))
# token count preview using the model tokenizer
from transformers import CLIPTokenizer
tok = CLIPTokenizer.from_pretrained('F:/dsh-tmp/models/counterfeit-v2.5/tokenizer')
style = spec['_style']
for emotion, expr in spec['characters']['Fiola']['emotions'].items():
    prompt = ', '.join([style['quality'], style['style'], spec['characters']['Fiola']['prompt'],
                        spec['characters']['Fiola']['framing'], expr, style['background']])
    print(emotion, len(tok(prompt).input_ids), 'tokens')
