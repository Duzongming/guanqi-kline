import sys
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
from gq.server import main
sys.exit(main())
