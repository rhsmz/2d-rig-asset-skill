"""各工程を個別実行するCLI。"""
import argparse
import json

from build import build
from complete import complete
from noise import adopt, detect, propose
from preview import inspect
from repair import repair_adopt, repair_export, repair_import
from workflow import handoff, replace, request, review


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='command',required=True)
    def cmd(name, func, args):
        p=sub.add_parser(name)
        for arg in args:
            p.add_argument(arg)
        p.set_defaults(func=func)
        return p
    cmd('build',build,['plan_path','output'])
    cmd('complete',complete,['layer','fill_mask','output']).add_argument('--max-steps',type=int,default=8)
    cmd('inspect',inspect,['root','output']).add_argument('--pose-path')
    cmd('noise-detect',detect,['image','output'])
    cmd('noise-propose',propose,['image','protect','output'])
    cmd('noise-adopt',adopt,['bundle','part_id','candidate_dir','approved_sha','output'])
    cmd('review',review,['bundle','part_id','status','expected_sha','output'])
    cmd('replace',replace,['bundle','revision','part_id','output'])
    cmd('handoff',handoff,['bundle','target','output'])
    cmd('generation-request',request,['bundle','part_id','provider','model','version','output'])
    cmd('repair-export',repair_export,['bundle','part_id','fill_mask','provider','model','model_version','output'])
    cmd('repair-import',repair_import,['bundle','job_dir','result','output']).add_argument('--pose-path')
    cmd('repair-adopt',repair_adopt,['bundle','candidate_dir','approved_sha','output'])
    args=vars(parser.parse_args())
    func=args.pop('func'); args.pop('command')
    if 'status' in args and args['status'] not in ('accepted','pending','rejected'):
        parser.error('invalid status')
    if 'target' in args and args['target'] not in ('spine','live2d'):
        parser.error('invalid target')
    result=func(**args)
    if result is not None:
        print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
