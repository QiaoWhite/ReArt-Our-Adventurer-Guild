import json
from pathlib import Path
prompt = ("画一张日式奇幻RPG风格的角色立绘：一位成年女性角色，全身站姿、正面视角；"
          "金棕色长直发、侧分刘海，细圆框眼镜，白色泡泡袖衬衫，棕色皮革束腰胸衣，深灰色长裙，双手自然交叠身前；"
          "日系动漫赛璐璐上色、干净线稿、五官精致、表情温和；纯白色背景，画面中只出现这一个人物，全身完整入画。")
Path('F:/dsh-tmp/doubao/jobs.json').write_text(
    json.dumps([{'name':'test-fiola','prompt':prompt,'wait':240}], ensure_ascii=False, indent=1),
    encoding='utf-8')
print('jobs written utf-8')
