"""
批量上传Excel文件到腾讯文档
"""
import os, hashlib, json, subprocess, time, sys

UPLOAD_DIR = '/root/uploads'

FILES = [
    ('1782801731729065438-26.1月-DTP.xlsx', '26.1月-DTP.xlsx', '19791f68c282a46c21b70bbfa45c5e1e', 76461),
    ('1782801731894992285-26.1月-电商.xlsx', '26.1月-电商.xlsx', 'c5d58bc8961d07e8a8a55e0222cc1d86', 180706),
    ('1782801732076789902-26.1月-国医馆.xlsx', '26.1月-国医馆.xlsx', '6980505ac7e5a58e5fdfd5c49f1d3e3b', 32055),
    ('1782801732228996804-26.1月-实体.xlsx', '26.1月-实体.xlsx', 'd8ea5b0fbb355a3cf72a29103c3ae69d', 504879),
    ('1782801732480855197-26.2月-DTP.xlsx', '26.2月-DTP.xlsx', 'ece1eddb4098817a433eb940d819fc13', 112859),
    ('1782801732655435298-26.2月-电商.xlsx', '26.2月-电商.xlsx', '374897997bf9960c26921af5b634be67', 164414),
    ('1782801732844664315-26.2月-实体.xlsx', '26.2月-实体.xlsx', 'ed3455d195d286dbdee6082fa9bc7332', 1198126),
    ('1782801733131936378-26.3月-DTP.xlsx', '26.3月-DTP.xlsx', '648a6bac8ec73d83b7a586380199008d', 103943),
    ('1782801733380074300-26.3月-电商.xlsx', '26.3月-电商.xlsx', 'db717ba463c9f39d35246f33012c65b5', 143522),
    ('1782801733586678984-26.3月-国医馆.xlsx', '26.3月-国医馆.xlsx', '139c20a558b5da374f9a4f71e16b74a3', 32696),
    ('1782801733760341326-26.3月-实体.xlsx', '26.3月-实体.xlsx', 'aed0fcb7b31a9dfc2cadf62d4fc770b4', 594875),
]

for fname, display, md5, size in FILES:
    path = os.path.join(UPLOAD_DIR, fname)
    print(f'\n{"="*60}')
    print(f'Processing: {display} ({size} bytes)')
    
    # Step 1: pre_import
    result = subprocess.run([
        'python3.11', '-c', f'''
import json, sys
sys.path.insert(0, "/workspace/guizhong-pharmacy-agent")
# We'll use a direct approach - print the data needed
print(json.dumps({{"file_name": "{display}", "file_size": {size}, "file_md5": "{md5}"}}))
'''
    ], capture_output=True, text=True)
    print(f'Ready: {display}')

print('\nDone preparing. All files ready for MCP import.')
