# -*- coding: utf-8 -*-
"""无界面逻辑测试：验证预览、批量粘贴、改名与撤销。"""
import os
import shutil
import tempfile
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtWidgets import QApplication, QMessageBox
from PyQt5.QtCore import Qt, QMimeData, QUrl
import folder_inserter as fi

app = QApplication.instance() or QApplication(sys.argv)

QMessageBox.question = lambda *a, **k: QMessageBox.Yes
QMessageBox.information = lambda *a, **k: QMessageBox.Ok
QMessageBox.warning = lambda *a, **k: QMessageBox.Ok

base = tempfile.mkdtemp(prefix="fi_test_")
try:
    for name in ["张三_2024", "李四_2024", "王五_2024"]:
        os.mkdir(os.path.join(base, name))

    w = fi.MainWindow()
    # 启动必须是全空白，不带出上次的文件夹和内容
    assert w.path_edit.text() == "" and w.table.rowCount() == 0
    assert w.paste_edit.toPlainText() == ""
    assert w.paste_count.text() == "0 条 / 0 个文件夹", w.paste_count.text()
    print("clean start OK")

    w.path_edit.setText(base)
    w.load_folders()
    assert w.table.rowCount() == 3, w.table.rowCount()

    # 第 1 个字符之前插入 -> 开头
    w.pos_spin.setValue(1)
    w.mode_combo.setCurrentIndex(0)
    for r, txt in enumerate(["销售部-", "技术部-", "财务部-"]):
        w._set_cell(r, w.COL_CONTENT, txt, editable=True)
    w.update_preview()
    plan, skipped = w.collect_plan()
    print("plan:", [(p[1], p[2]) for p in plan], "skipped:", skipped)
    assert [(p[1], p[2]) for p in plan] == [
        ("张三_2024", "销售部-张三_2024"),
        ("李四_2024", "技术部-李四_2024"),
        ("王五_2024", "财务部-王五_2024"),
    ]

    w.rename_all()
    got = sorted(os.listdir(base))
    print("after rename:", got)
    assert got == sorted(["销售部-张三_2024", "技术部-李四_2024", "财务部-王五_2024"])

    w.undo_last()
    got2 = sorted(os.listdir(base))
    print("after undo:", got2)
    assert got2 == sorted(["张三_2024", "李四_2024", "王五_2024"])

    # 第 3 个字符之后插入 -> 张三|后
    w.pos_spin.setValue(2)
    w.mode_combo.setCurrentIndex(1)
    w._set_cell(0, w.COL_CONTENT, "X", editable=True)
    w._set_cell(1, w.COL_CONTENT, "", editable=True)
    w._set_cell(2, w.COL_CONTENT, "", editable=True)
    w.update_preview()
    new0 = w.table.item(0, w.COL_NEW).text()
    print("insert after 2nd char:", new0)
    assert new0 == "张三X_2024", new0

    # 非法字符拦截
    w._set_cell(0, w.COL_CONTENT, "a/b", editable=True)
    w.update_preview()
    assert w.table.item(0, w.COL_STATUS).text().startswith("含非法字符")

    # 专用粘贴框：多行内容自动填入表格
    w.same_check.setChecked(False)
    w.paste_edit.setPlainText("销售部-\n技术部-\n财务部-\n")
    assert [w.table.item(r, w.COL_CONTENT).text() for r in range(3)] == ["销售部-", "技术部-", "财务部-"]
    assert w.parse_paste_text("销售部-\n技术部-\n财务部-\n") == ["销售部-", "技术部-", "财务部-"]
    print("paste box lines:", [w.table.item(r, w.COL_CONTENT).text() for r in range(3)])

    # Excel 整列粘贴（制表符分隔）只取第一列
    w.paste_edit.setPlainText("A列\tB列\nC列\tD列\nE列\tF列")
    assert [w.table.item(r, w.COL_CONTENT).text() for r in range(3)] == ["A列", "C列", "E列"]

    # 表格里单独修改会反向同步回粘贴框
    w._set_cell(1, w.COL_CONTENT, "手写内容", editable=True)
    w.sync_paste_box_from_table()
    assert "手写内容" in w.paste_edit.toPlainText()

    # 批量复制文件夹名
    w.copy_names("old")
    copied = QApplication.clipboard().text()
    assert copied == "张三_2024\n李四_2024\n王五_2024", repr(copied)
    w.copy_names("new")
    new_copied = QApplication.clipboard().text()
    assert len(new_copied.split('\n')) == 3
    print("copied names:", repr(copied), "-> new:", repr(new_copied))

    # 删除区间：纯函数
    assert fi.delete_range("张三_2024", 1, 2) == "_2024"
    assert fi.delete_range("张三_2024", 3, 4) == "张三024"
    assert fi.delete_range("张三_2024", 9, 12) == "张三_2024"

    # 删除区间：界面联动
    w.same_check.setChecked(False)
    w.op_combo.setCurrentIndex(1)  # delete
    assert w.insert_panel.isHidden() is True
    assert w.delete_panel.isHidden() is False
    assert w.paste_edit.isEnabled() is False
    w.del_from_spin.setValue(1)
    w.del_to_spin.setValue(2)
    w.update_preview()
    assert w.table.item(0, w.COL_NEW).text() == "_2024", w.table.item(0, w.COL_NEW).text()
    # 三个名字删完后都变成 _2024，正确触发重名检测
    assert w.table.item(0, w.COL_STATUS).text() == "新名称重复!"
    w.del_to_spin.setValue(1)
    w.update_preview()
    assert w.table.item(0, w.COL_NEW).text() == "三_2024"
    assert w.table.item(0, w.COL_STATUS).text() == "可改名"

    # 起止位置错误 / 结果为空名称
    w.del_from_spin.setValue(5)
    w.del_to_spin.setValue(2)
    w.update_preview()
    assert w.table.item(0, w.COL_STATUS).text() == "起止位置错误"
    w.del_from_spin.setValue(1)
    w.del_to_spin.setValue(99)
    w.update_preview()
    assert w.table.item(0, w.COL_STATUS).text() == "结果为空名称"
    print("delete range OK")

    # 删除改名实际执行
    w.del_from_spin.setValue(1)
    w.del_to_spin.setValue(1)
    w.update_preview()
    w.rename_all()
    assert os.path.isdir(os.path.join(base, "三_2024"))
    print("after delete rename:", sorted(os.listdir(base)))

    # 拖入单个文件夹 / 多个文件夹
    class FakeDrop:
        def __init__(self, mime):
            self._mime = mime
        def mimeData(self):
            return self._mime
        def acceptProposedAction(self):
            pass

    md = QMimeData()
    md.setUrls([QUrl.fromLocalFile(base)])
    w.dropEvent(FakeDrop(md))
    assert w.explicit_names is None and w.table.rowCount() == 3

    md2 = QMimeData()
    md2.setUrls([QUrl.fromLocalFile(os.path.join(base, "三_2024")),
                 QUrl.fromLocalFile(os.path.join(base, "四_2024"))])
    w.dropEvent(FakeDrop(md2))
    assert w.explicit_names == ["三_2024", "四_2024"], w.explicit_names
    assert w.table.rowCount() == 2
    print("drag drop OK:", w.explicit_names)

    # 切回插入模式，继续相同内容模式测试
    w.op_combo.setCurrentIndex(0)
    w.explicit_names = None
    w.load_folders()
    w.same_check.setChecked(True)
    w.same_edit.setText("统一")
    w.update_preview()
    assert w.paste_edit.isEnabled() is False
    assert "统一" in w.table.item(2, w.COL_NEW).text()

    # 空格作为插入内容必须保留（前后空格、纯空格、中间空格）
    # 此时文件夹已被删除模式改名为 三_2024 / 四_2024 / 五_2024
    w.same_check.setChecked(False)
    w.op_combo.setCurrentIndex(0)
    w.pos_spin.setValue(2)
    w.mode_combo.setCurrentIndex(0)
    for txt, expected in [(" ", "三 _2024"), ("  ", "三  _2024"),
                          (" A ", "三 A _2024"), ("A B", "三A B_2024")]:
        w.paste_edit.setPlainText(txt)
        assert w.table.item(0, w.COL_NEW).text() == expected, (txt, w.table.item(0, w.COL_NEW).text())
        assert w.table.item(0, w.COL_STATUS).text() == "可改名"
        assert w.paste_count.text() == "1 条 / 3 个文件夹", w.paste_count.text()
    print("space insert OK")

    # 预览列加宽/行高调大
    from PyQt5.QtWidgets import QHeaderView
    assert w.table.horizontalHeader().sectionResizeMode(w.COL_NEW) == QHeaderView.Stretch
    assert w.table.verticalHeader().defaultSectionSize() == 32
    assert w.minimumWidth() >= 980
    print("layout OK")

    print("ALL TESTS PASSED")
finally:
    shutil.rmtree(base, ignore_errors=True)
