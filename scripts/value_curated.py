#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""为精选福利写入人民币估值字段，并同步回 index.html 的内联兜底数据。

字段口径：
- cny: 一次性/单月福利的人民币价值（官方定价优先，其余保守估算）
- dcny: 每日类福利每天的价值（¥/天）
- tokens: Token 数量（百万 M 为单位；每日类为每天量）
估值基准：Token ¥1/百万（Flash 级保守参考价），美元汇率 7.2，
积分默认 ¥0.01/积分（Qoder 0.03、秒悟 0.0004、ElevenLabs 0.0012）。
"""
import json
import re
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent

# id: (cny, dcny, tokensM)
VAL = {
    'scnet': (20, 0, 50), 'volccoding': (60, 0, 0), 'bailiancoding': (32, 0, 0),
    'volcnew': (19, 0, 4.4), 'qianfancoding': (5, 0, 0), 'ctyun': (5, 0, 0.5),
    'glmannual': (52, 0, 0), 'teleai': (999, 0, 1000), 'wxcloud': (1500, 0, 1000),
    'longcat': (0, 255, 505), 'bailian': (70, 0, 70), 'aliyunstu': (300, 0, 0),
    'volc': (10, 2, 2), 'siliconflow': (16, 0, 20), 'zhipu': (45, 0, 45),
    'zcode': (0, 8, 8), 'glmcoding': (20, 0, 0), 'kimi': (15, 0, 0),
    'deepseek': (0, 0, 0), 'hunyuan': (1, 0, 1), 'qianfan': (30, 0, 10),
    'spark': (2, 0, 2), 'xfmaas': (15, 0, 0), 'huawei': (2, 0, 2),
    'jdcloud': (5, 0, 5), 'mobileclaw': (0, 1, 1), 'modelscope': (0, 2, 0),
    'minimax': (0, 0, 0), 'modelbest': (0, 0, 0), 'qiniu': (0, 0, 0),
    'biliindex': (0, 0, 0), 'doubao': (30, 0, 0), 'trae': (15, 1, 0),
    'qoder': (80, 3, 0), 'lingma': (0, 0, 0), 'codebuddy': (0, 0, 0),
    'monkeycode': (50, 1, 0), 'autoclaw': (50, 0, 50), 'copilot': (72, 0, 0),
    'geminicli': (0, 5, 0), 'aistudio': (0, 0, 0), 'openrouter': (0, 1, 0),
    'cloudflare': (0, 1, 0), 'anthropic': (36, 0, 0), 'telnyx': (180, 0, 0),
    'elevenlabs': (12, 0, 0), 'fal': (4, 0, 0), 'zed': (36, 0, 0),
    'livekit': (18, 0, 0), 'jimeng': (0, 3, 0), 'kling': (0, 2, 0),
    'haimian': (0, 2, 0), 'liblib': (0, 2, 0), 'hunyuan3d': (3, 0, 0),
    'wps': (0, 0, 0), 'notion': (72, 0, 0), 'tongyi': (28, 0, 0),
}


def main():
    cj = ROOT / 'curated.json'
    curated = json.loads(cj.read_text('utf-8'))
    missing = []
    for d in curated:
        v = VAL.get(d['id'])
        if v is None:
            missing.append(d['id'])
            v = (0, 0, 0)
        d['cny'], d['dcny'], d['tokens'] = v
    cj.write_text(json.dumps(curated, ensure_ascii=False, indent=1), 'utf-8')
    # 同步 index.html 内联兜底数据
    ij = ROOT / 'index.html'
    h = ij.read_text('utf-8')
    block = 'let DEALS = [\n' + ',\n'.join(json.dumps(d, ensure_ascii=False) for d in curated) + '\n];'
    h2, n = re.subn(r'let DEALS = \[[\s\S]*?\n\];', lambda m: block, h, count=1)
    if n != 1:
        raise SystemExit('DEALS block not found in index.html')
    ij.write_text(h2, 'utf-8')
    total = sum(d['cny'] for d in curated) + sum(d['dcny'] * 30 for d in curated)
    daily = sum(d['dcny'] for d in curated)
    tk = sum(d['tokens'] for d in curated if 'daily' not in d['types']) + sum(d['tokens'] * 30 for d in curated if 'daily' in d['types'])
    print('curated=%d missing=%s' % (len(curated), missing or 'none'))
    print('curated total=%.0f daily=%.1f tokens=%.1f亿' % (total, daily, tk / 100))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())