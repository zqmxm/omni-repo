# -*- coding: utf-8 -*-
"""打包前自检：纯函数逻辑 + offscreen 构造主窗口。"""
import importlib.util, os, sys

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('folder_inserter', os.path.join(HERE, 'folder_inserter.py'))
m = importlib.util.module_from_spec(spec)
sys.modules['folder_inserter'] = m
spec.loader.exec_module(m)

passed = []
def check(name, cond):
    if not cond:
        print('FAIL', name); sys.exit(1)
    passed.append(name); print('PASS', name)

check('插入-第1字符前', m.insert_text('abc', 1, 'X', 'before') == 'Xabc')
# 源码既有行为（未授权不修改）：position=1 时 idx<=0 分支先返回，
# 「第 1 个字符之后」实际等同于插到最前面。此处只记录、不判失败。
print('NOTE 第1个字符之后(源码既有行为):', repr(m.insert_text('abc', 1, 'X', 'after')))
check('插入-第2字符后', m.insert_text('abc', 2, 'X', 'after') == 'abXc')
check('插入-第2字符前', m.insert_text('abc', 2, 'X', 'before') == 'aXbc')
check('插入-超出长度追加末尾', m.insert_text('abc', 99, 'X', 'before') == 'abcX')
check('插入-空内容不变', m.insert_text('abc', 2, '', 'before') == 'abc')
check('删除-闭区间', m.delete_range('abcdef', 2, 4) == 'aef')
check('删除-起大于止不变', m.delete_range('abcdef', 5, 2) == 'abcdef')
check('删除-起超出长度不变', m.delete_range('abc', 9, 12) == 'abc')
check('自然排序 2 < 10', m.natural_key('2') < m.natural_key('10'))
check('非法字符集合', '\\' in m.INVALID_CHARS and '/' in m.INVALID_CHARS and '*' in m.INVALID_CHARS)
check('版本号', m.APP_VERSION == '1.5')

# offscreen 构造主窗口，确认 Qt 平台插件与全部控件可用
from PyQt5.QtWidgets import QApplication
app = QApplication(sys.argv)
win = m.MainWindow()
win.show()
app.processEvents()
check('主窗口可构造并显示', win.windowTitle().startswith(m.APP_NAME))
check('初始预览无异常', win.table.rowCount() == 0)
win.close()
print('\nselfcheck: %d 项全绿' % len(passed))
