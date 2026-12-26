"""独自の幾何学ロボットを生成する。第三者素材を使用しない。"""
import json
from pathlib import Path
from PIL import Image, ImageDraw

ROOT=Path(__file__).resolve().parent/'robot'

def main():
    ROOT.mkdir(exist_ok=False)
    size=(256,320)
    master=Image.new('RGBA',size)
    parts=[]
    def part(name,order,pivot,parent,side,shapes):
        layer=Image.new('RGBA',size)
        d=ImageDraw.Draw(layer)
        for kind,box,color in shapes:
            getattr(d,kind)(box,fill=color,outline='#263448',width=3)
        layer.save(ROOT/f'{name}.png')
        master.alpha_composite(layer)
        parts.append(dict(id=name,layer=f'{name}.png',draw_order=order,pivot=pivot,parent=parent,side=side,
                          provenance=dict(provider='local',model='geometry',version='1',method='existing-layer')))
    # 各部品は重なりを残し、関節を回転できるように設計する。
    part('leg_r',0,[109,220],'torso','right',[('rectangle',(92,207,121,283),'#547c95')])
    part('leg_l',1,[146,220],'torso','left',[('rectangle',(133,207,162,283),'#547c95')])
    part('foot_r',2,[109,278],'leg_r','right',[('ellipse',(84,269,124,295),'#edb55c')])
    part('foot_l',3,[146,278],'leg_l','left',[('ellipse',(132,269,174,295),'#edb55c')])
    part('arm_r',4,[83,148],'torso','right',[('ellipse',(60,131,101,199),'#547c95')])
    part('hand_r',5,[80,190],'arm_r','right',[('ellipse',(64,177,96,211),'#edb55c')])
    part('torso',6,[128,210],None,'center',[('rectangle',(84,126,172,225),'#6aa7ac'),('rectangle',(103,153,153,184),'#edb55c')])
    part('arm_l',7,[173,148],'torso','left',[('ellipse',(155,131,196,199),'#547c95')])
    part('hand_l',8,[177,190],'arm_l','left',[('ellipse',(160,177,193,211),'#edb55c')])
    part('head',9,[128,130],'torso','center',[('ellipse',(75,35,181,141),'#6aa7ac')])
    part('eyes',10,[128,80],'head','center',[('ellipse',(94,69,116,91),'#f7f3e1'),('ellipse',(140,69,162,91),'#f7f3e1')])
    part('mouth',11,[128,106],'head','center',[('rectangle',(114,103,142,111),'#edb55c')])
    master.save(ROOT/'master.png')
    (ROOT/'plan.json').write_text(json.dumps(dict(master='master.png',view='front',granularity='medium',motions=['idle','walk','run','attack'],parts=parts),indent=2))
    poses={'idle':{'angles':{'head':3}},'walk':{'angles':{'leg_l':20,'leg_r':-20,'arm_r':25,'arm_l':-25}},'run':{'angles':{'leg_l':40,'leg_r':-35,'arm_r':40,'arm_l':-40}},'attack':{'angles':{'arm_l':-85,'hand_l':15}}}
    (ROOT/'poses.json').write_text(json.dumps(poses,indent=2))

if __name__=='__main__': main()
