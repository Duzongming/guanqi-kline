import os, sys
if sys.stdout is None:                                   # pythonw（计划任务）没有控制台，写到日志
    sys.stdout = sys.stderr = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', '自动下载日志.txt'), 'a', encoding='utf-8', buffering=1)
    import time
    print('\n==', time.strftime('%Y-%m-%d %H:%M:%S'), ' '.join(sys.argv[1:]))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
from gq.server import main
sys.exit(main())
