"""从本地归档重建租金分析和离线网页，默认保留已交付的报告 PDF。"""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def run(*cmd, cwd=ROOT):
    print('运行', ' '.join(map(str, cmd)), flush=True)
    subprocess.run(cmd, cwd=cwd, check=True, env=dict(os.environ, PYTHONUTF8='1', OPENBLAS_NUM_THREADS='1'))


def paper():
    path = ROOT/'report/latex'
    with tempfile.TemporaryDirectory() as tmp:
        for _ in range(2):
            run('xelatex', '-interaction=nonstopmode', '-halt-on-error', '-output-directory='+tmp,
                '项目报告.tex', cwd=path)
        shutil.copyfile(Path(tmp)/'项目报告.pdf', ROOT/'report/项目报告.pdf')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', action='store_true', help='额外运行本地 Playwright 测试')
    parser.add_argument('--paper', action='store_true', help='使用 XeLaTeX 编译两次并更新报告')
    parser.add_argument('--verify-only', action='store_true', help='仅验证已有产物')
    args = parser.parse_args()
    if args.paper and args.verify_only:
        parser.error('仅验证时不能编译报告')
    if not args.verify_only:
        for stage in ('train', 'build_report', 'run_analysis', 'build_demo'):
            run(sys.executable, HERE/(stage+'.py'))
        if args.paper:
            paper()
    for stage in ('verify', 'verify_analysis', 'verify_june'):
        run(sys.executable, HERE/(stage+'.py'))
    if args.browser:
        run('node', HERE/'verify_demo.cjs')


if __name__ == '__main__':
    main()
