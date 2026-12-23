"""所有测试只用临时数据库，绝不碰 data/guanqi.db。"""
import os, tempfile
os.environ['GQ_DB'] = os.path.join(tempfile.mkdtemp(), 't.db')
