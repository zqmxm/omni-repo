# pydisasm version 6.3.0
# CPython Python bytecode 3.11 (3495)
#   Disassembled from CPython Python 3.13.14 (main, Jun 11 2026, 04:04:46) [MSC v.1944 64 bit (AMD64)]
# Timestamp in code: 0 (1970-01-01 08:00:00)
# Source code size mod 2**32: 0 bytes
# Method Name:       <module>
# Filename:          app.py
# Argument count:    0
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  0
# Stack size:        5
# Flags:             0x01000000 (0x1000000)
# First Line:        1
# Constants:
#    0: 'Excel 多条件匹配工具 —— 图形界面.'
#    1: 0
#    2: ('annotations',)
#    3: None
#    4: ('dataclass',)
#    5: ('ttk', 'filedialog', 'messagebox')
#    6: ('TkinterDnD', 'DND_FILES')
#    7: True
#    8: False
#    9: ('MatchConfig', 'ColumnDef', 'list_sheets', 'read_headers', 'preview_match', 'execute_match', 'col_to_idx')
#   10: 'Excel 多条件匹配工具  v1.1'
#   11: ('.xlsx', '.xlsm', '.xltx', '.xltm')
#   12: 'path'
#   13: 'str'
#   14: 'return'
#   15: 'bool'
#   16: <Code311 code object is_excel at 0x244329d2e40, file app.py>, line 31
#   17: 'data'
#   18: 'list[str]'
#   19: <Code311 code object clean_dnd_path at 0x24432b89950, file app.py>, line 35
#   20: <Code311 code object TablePanel at 0x24432be0160, file app.py>, line 60
#   21: 'TablePanel'
#   22: <Code311 code object ConditionRow at 0x24432be05a0, file app.py>, line 166
#   23: 'ConditionRow'
#   24: <Code311 code object App at 0x24432be2be0, file app.py>, line 191
#   25: 'App'
#   26: <Code311 code object _selftest at 0x24432be2f10, file app.py>, line 522
#   27: <Code311 code object main at 0x24432be2e00, file app.py>, line 558
#   28: '__main__'
#   29: ('path', 'str', 'return', 'bool')
#   30: ('data', 'str', 'return', 'list[str]')
# Names:
#    0: __doc__
#    1: __future__
#    2: annotations
#    3: os
#    4: sys
#    5: threading
#    6: traceback
#    7: dataclasses
#    8: dataclass
#    9: tkinter
#   10: tk
#   11: ttk
#   12: filedialog
#   13: messagebox
#   14: tkinterdnd2
#   15: TkinterDnD
#   16: DND_FILES
#   17: DND_AVAILABLE
#   18: Exception
#   19: matcher_core
#   20: MatchConfig
#   21: ColumnDef
#   22: list_sheets
#   23: read_headers
#   24: preview_match
#   25: execute_match
#   26: col_to_idx
#   27: APP_TITLE
#   28: SUPPORTED_EXT
#   29: is_excel
#   30: clean_dnd_path
#   31: LabelFrame
#   32: TablePanel
#   33: Frame
#   34: ConditionRow
#   35: Tk
#   36: App
#   37: _selftest
#   38: main
#   39: __name__

  0:           0 RESUME               0

  2:           2 LOAD_CONST           ("Excel 多条件匹配工具 —— 图形界面.")
               4 STORE_NAME           (__doc__)

  3:           6 LOAD_CONST           (0)
               8 LOAD_CONST           (('annotations',))
              10 IMPORT_NAME          (__future__)
              12 IMPORT_FROM          (annotations)
              14 STORE_NAME           (annotations)
              16 POP_TOP

  5:          18 LOAD_CONST           (0)
              20 LOAD_CONST           (None)
              22 IMPORT_NAME          (os)
              24 STORE_NAME           (os)

  6:          26 LOAD_CONST           (0)
              28 LOAD_CONST           (None)
              30 IMPORT_NAME          (sys)
              32 STORE_NAME           (sys)

  7:          34 LOAD_CONST           (0)
              36 LOAD_CONST           (None)
              38 IMPORT_NAME          (threading)
              40 STORE_NAME           (threading)

  8:          42 LOAD_CONST           (0)
              44 LOAD_CONST           (None)
              46 IMPORT_NAME          (traceback)
              48 STORE_NAME           (traceback)

  9:          50 LOAD_CONST           (0)
              52 LOAD_CONST           (('dataclass',))
              54 IMPORT_NAME          (dataclasses)
              56 IMPORT_FROM          (dataclass)
              58 STORE_NAME           (dataclass)
              60 POP_TOP

 11:          62 LOAD_CONST           (0)
              64 LOAD_CONST           (None)
              66 IMPORT_NAME          (tkinter)
              68 STORE_NAME           (tk)

 12:          70 LOAD_CONST           (0)
              72 LOAD_CONST           (('ttk', 'filedialog', 'messagebox'))
              74 IMPORT_NAME          (tkinter)
              76 IMPORT_FROM          (ttk)
              78 STORE_NAME           (ttk)
              80 IMPORT_FROM          (filedialog)
              82 STORE_NAME           (filedialog)
              84 IMPORT_FROM          (messagebox)
              86 STORE_NAME           (messagebox)
              88 POP_TOP

 14:          90 NOP

 15:          92 LOAD_CONST           (0)
              94 LOAD_CONST           (('TkinterDnD', 'DND_FILES'))
              96 IMPORT_NAME          (tkinterdnd2)
              98 IMPORT_FROM          (TkinterDnD)
             100 STORE_NAME           (TkinterDnD)
             102 IMPORT_FROM          (DND_FILES)
             104 STORE_NAME           (DND_FILES)
             106 POP_TOP

 16:         108 LOAD_CONST           (True)
             110 STORE_NAME           (DND_AVAILABLE)
             112 JUMP_FORWARD         (to 144)
             114 PUSH_EXC_INFO

 17:         116 LOAD_NAME            (Exception)
             118 CHECK_EXC_MATCH
             120 POP_JUMP_FORWARD_IF_FALSE (to 136)
             122 POP_TOP

 18:         124 LOAD_CONST           (False)
             126 STORE_NAME           (DND_AVAILABLE)

 19:         128 LOAD_CONST           (None)
             130 STORE_NAME           (DND_FILES)
             132 POP_EXCEPT
             134 JUMP_FORWARD         (to 144)

 17:     >>  136 RERAISE              0
             138 COPY                 3
             140 POP_EXCEPT
             142 RERAISE              1

 21:     >>  144 LOAD_CONST           (0)
             146 LOAD_CONST           (('MatchConfig', 'ColumnDef', 'list_sheets', 'read_headers', 'preview_match', 'execute_match', 'col_to_idx'))
             148 IMPORT_NAME          (matcher_core)
             150 IMPORT_FROM          (MatchConfig)
             152 STORE_NAME           (MatchConfig)
             154 IMPORT_FROM          (ColumnDef)
             156 STORE_NAME           (ColumnDef)
             158 IMPORT_FROM          (list_sheets)
             160 STORE_NAME           (list_sheets)
             162 IMPORT_FROM          (read_headers)
             164 STORE_NAME           (read_headers)
             166 IMPORT_FROM          (preview_match)
             168 STORE_NAME           (preview_match)
             170 IMPORT_FROM          (execute_match)
             172 STORE_NAME           (execute_match)
             174 IMPORT_FROM          (col_to_idx)
             176 STORE_NAME           (col_to_idx)
             178 POP_TOP

 27:         180 LOAD_CONST           ("Excel 多条件匹配工具  v1.1")
             182 STORE_NAME           (APP_TITLE)

 28:         184 LOAD_CONST           (('.xlsx', '.xlsm', '.xltx', '.xltm'))
             186 STORE_NAME           (SUPPORTED_EXT)

 31:         188 LOAD_CONST           (('path', 'str', 'return', 'bool'))
             190 LOAD_CONST           (<Code311 code object is_excel at 0x244329d2e40, file app.py>, line 31)
             192 MAKE_FUNCTION        (annotation)
             194 STORE_NAME           (is_excel)

 35:         196 LOAD_CONST           (('data', 'str', 'return', 'list[str]'))
             198 LOAD_CONST           (<Code311 code object clean_dnd_path at 0x24432b89950, file app.py>, line 35)
             200 MAKE_FUNCTION        (annotation)
             202 STORE_NAME           (clean_dnd_path)

 60:         204 PUSH_NULL
             206 LOAD_BUILD_CLASS
             208 LOAD_CONST           (<Code311 code object TablePanel at 0x24432be0160, file app.py>, line 60)
             210 MAKE_FUNCTION        (No arguments)
             212 LOAD_CONST           ("TablePanel")
             214 LOAD_NAME            (ttk)
             216 LOAD_ATTR            (LabelFrame)
             226 PRECALL              3
             230 CALL                 3
             240 STORE_NAME           (TablePanel)

166:         242 PUSH_NULL
             244 LOAD_BUILD_CLASS
             246 LOAD_CONST           (<Code311 code object ConditionRow at 0x24432be05a0, file app.py>, line 166)
             248 MAKE_FUNCTION        (No arguments)
             250 LOAD_CONST           ("ConditionRow")
             252 LOAD_NAME            (ttk)
             254 LOAD_ATTR            (Frame)
             264 PRECALL              3
             268 CALL                 3
             278 STORE_NAME           (ConditionRow)

191:         280 PUSH_NULL
             282 LOAD_BUILD_CLASS
             284 LOAD_CONST           (<Code311 code object App at 0x24432be2be0, file app.py>, line 191)
             286 MAKE_FUNCTION        (No arguments)
             288 LOAD_CONST           ("App")
             290 LOAD_NAME            (DND_AVAILABLE)
             292 POP_JUMP_FORWARD_IF_FALSE (to 308)
             294 LOAD_NAME            (tk)
             296 LOAD_ATTR            (Tk)
             306 JUMP_FORWARD         (to 320)
         >>  308 LOAD_NAME            (tk)
             310 LOAD_ATTR            (Tk)
         >>  320 PRECALL              3
             324 CALL                 3
             334 STORE_NAME           (App)

522:         336 LOAD_CONST           (<Code311 code object _selftest at 0x24432be2f10, file app.py>, line 522)
             338 MAKE_FUNCTION        (No arguments)
             340 STORE_NAME           (_selftest)

558:         342 LOAD_CONST           (<Code311 code object main at 0x24432be2e00, file app.py>, line 558)
             344 MAKE_FUNCTION        (No arguments)
             346 STORE_NAME           (main)

566:         348 LOAD_NAME            (__name__)
             350 LOAD_CONST           ("__main__")
             352 COMPARE_OP           (==)
             358 POP_JUMP_FORWARD_IF_FALSE (to 384)

567:         360 PUSH_NULL
             362 LOAD_NAME            (main)
             364 PRECALL              0
             368 CALL                 0
             378 POP_TOP
             380 LOAD_CONST           (None)
             382 RETURN_VALUE

566:     >>  384 LOAD_CONST           (None)
             386 RETURN_VALUE

ExceptionTable:
  92 to 110 -> 114 [0]
  114 to 130 -> 138 [1] lasti
  136 to 136 -> 138 [1] lasti

# Method Name:       is_excel
# Filename:          app.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  1
# Stack size:        3
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        31
# Constants:
#    0: None
# Names:
#    0: lower
#    1: endswith
#    2: SUPPORTED_EXT
# Varnames:
#	path
# Positional arguments:
#	path

 31:           0 RESUME               0

 32:           2 LOAD_FAST            (path)
               4 LOAD_METHOD          (lower)
              26 PRECALL              0
              30 CALL                 0
              40 LOAD_METHOD          (endswith)
              62 LOAD_GLOBAL          (SUPPORTED_EXT)
              74 PRECALL              1
              78 CALL                 1
              88 RETURN_VALUE


# Method Name:       clean_dnd_path
# Filename:          app.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  5
# Stack size:        4
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        35
# Constants:
#    0: '解析拖放返回的路径串，兼容 {path} 与带空格的多个文件。'
#    1: ''
#    2: False
#    3: '{'
#    4: True
#    5: '}'
#    6: ' '
#    7: <Code311 code object <listcomp> at 0x24432b896d0, file app.py>, line 57
# Names:
#    0: append
# Varnames:
#	data, paths, buf, brace, ch
# Positional arguments:
#	data
# Local variables:
#    1: paths
#    2: buf
#    3: brace
#    4: ch

 35:           0 RESUME               0

 37:           2 BUILD_LIST           0
               4 STORE_FAST           (paths)

 38:           6 LOAD_CONST           ("")
               8 STORE_FAST           (buf)

 39:          10 LOAD_CONST           (False)
              12 STORE_FAST           (brace)

 40:          14 LOAD_FAST            (data)
              16 GET_ITER
              18 FOR_ITER             (to 192)
              20 STORE_FAST           (ch)

 41:          22 LOAD_FAST            (ch)
              24 LOAD_CONST           ("{")
              26 COMPARE_OP           (==)
              32 POP_JUMP_FORWARD_IF_FALSE (to 44)

 42:          34 LOAD_CONST           (True)
              36 STORE_FAST           (brace)

 43:          38 LOAD_CONST           ("")
              40 STORE_FAST           (buf)
              42 JUMP_BACKWARD        (to 18)

 44:     >>   44 LOAD_FAST            (ch)
              46 LOAD_CONST           ("}")
              48 COMPARE_OP           (==)
              54 POP_JUMP_FORWARD_IF_FALSE (to 112)

 45:          56 LOAD_CONST           (False)
              58 STORE_FAST           (brace)

 46:          60 LOAD_FAST            (buf)
              62 POP_JUMP_FORWARD_IF_FALSE (to 110)

 47:          64 LOAD_FAST            (paths)
              66 LOAD_METHOD          (append)
              88 LOAD_FAST            (buf)
              90 PRECALL              1
              94 CALL                 1
             104 POP_TOP

 48:         106 LOAD_CONST           ("")
             108 STORE_FAST           (buf)
         >>  110 JUMP_BACKWARD        (to 18)

 49:     >>  112 LOAD_FAST            (ch)
             114 LOAD_CONST           (" ")
             116 COMPARE_OP           (==)
             122 POP_JUMP_FORWARD_IF_FALSE (to 180)
             124 LOAD_FAST            (brace)
             126 POP_JUMP_FORWARD_IF_TRUE (to 180)

 50:         128 LOAD_FAST            (buf)
             130 POP_JUMP_FORWARD_IF_FALSE (to 178)

 51:         132 LOAD_FAST            (paths)
             134 LOAD_METHOD          (append)
             156 LOAD_FAST            (buf)
             158 PRECALL              1
             162 CALL                 1
             172 POP_TOP

 52:         174 LOAD_CONST           ("")
             176 STORE_FAST           (buf)
         >>  178 JUMP_BACKWARD        (to 18)

 54:     >>  180 LOAD_FAST            (buf)
             182 LOAD_FAST            (ch)
             184 BINARY_OP            (+=)
             188 STORE_FAST           (buf)
             190 JUMP_BACKWARD        (to 18)

 55:     >>  192 LOAD_FAST            (buf)
             194 POP_JUMP_FORWARD_IF_FALSE (to 238)

 56:         196 LOAD_FAST            (paths)
             198 LOAD_METHOD          (append)
             220 LOAD_FAST            (buf)
             222 PRECALL              1
             226 CALL                 1
             236 POP_TOP

 57:     >>  238 LOAD_CONST           (<Code311 code object <listcomp> at 0x24432b896d0, file app.py>, line 57)
             240 MAKE_FUNCTION        (No arguments)
             242 LOAD_FAST            (paths)
             244 GET_ITER
             246 PRECALL              0
             250 CALL                 0
             260 RETURN_VALUE


# Method Name:       TablePanel
# Filename:          app.py
# Argument count:    0
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  0
# Stack size:        3
# Flags:             0x01000000 (0x1000000)
# First Line:        60
# Constants:
#    0: 'TablePanel'
#    1: '单个表格的选择区：文件 + sheet。表头固定按第1行处理（自动跳过空行）。'
#    2: 'title'
#    3: 'str'
#    4: 'role'
#    5: <Code311 code object __init__ at 0x24432b816e0, file app.py>, line 63
#    6: <Code311 code object _build at 0x24432b6e7b0, file app.py>, line 73
#    7: <Code311 code object _browse at 0x24432b1f8a0, file app.py>, line 98
#    8: <Code311 code object _on_drop at 0x24432b1f680, file app.py>, line 106
#    9: 'path'
#   10: <Code311 code object load_file at 0x24432b1f9b0, file app.py>, line 111
#   11: <Code311 code object _reload_headers at 0x24432b1fac0, file app.py>, line 137
#   12: 'return'
#   13: 'list[str]'
#   14: <Code311 code object column_options at 0x24432b1fce0, file app.py>, line 146
#   15: 'display'
#   16: <Code311 code object col_letter_from_display at 0x24432b1fdf0, file app.py>, line 151
#   17: <Code311 code object sheet at 0x24432b1ff00, file app.py>, line 156
#   18: 'int'
#   19: <Code311 code object header_rows at 0x24432be0050, file app.py>, line 160
#   20: ('title', 'str', 'role', 'str')
#   21: ('path', 'str')
#   22: ('return', 'list[str]')
#   23: ('display', 'str', 'return', 'str')
#   24: ('return', 'str')
#   25: ('return', 'int')
# Names:
#    0: __name__
#    1: __module__
#    2: __qualname__
#    3: __doc__
#    4: __init__
#    5: _build
#    6: _browse
#    7: _on_drop
#    8: load_file
#    9: _reload_headers
#   10: column_options
#   11: col_letter_from_display
#   12: property
#   13: sheet
#   14: header_rows
#   15: __classcell__
# Cell variables:
#    0: __class__
               0 MAKE_CELL            (__class__)

 60:           2 RESUME               0
               4 LOAD_NAME            (__name__)
               6 STORE_NAME           (__module__)
               8 LOAD_CONST           ("TablePanel")
              10 STORE_NAME           (__qualname__)

 61:          12 LOAD_CONST           ("单个表格的选择区：文件 + sheet。表头固定按第1行处理（自动跳过空行）。")
              14 STORE_NAME           (__doc__)

 63:          16 LOAD_CONST           (('title', 'str', 'role', 'str'))
              18 LOAD_CLOSURE         (__class__)
              20 BUILD_TUPLE          1
              22 LOAD_CONST           (<Code311 code object __init__ at 0x24432b816e0, file app.py>, line 63)
              24 MAKE_FUNCTION        (annotation, closure)
              26 STORE_NAME           (__init__)

 73:          28 LOAD_CONST           (<Code311 code object _build at 0x24432b6e7b0, file app.py>, line 73)
              30 MAKE_FUNCTION        (No arguments)
              32 STORE_NAME           (_build)

 98:          34 LOAD_CONST           (<Code311 code object _browse at 0x24432b1f8a0, file app.py>, line 98)
              36 MAKE_FUNCTION        (No arguments)
              38 STORE_NAME           (_browse)

106:          40 LOAD_CONST           (<Code311 code object _on_drop at 0x24432b1f680, file app.py>, line 106)
              42 MAKE_FUNCTION        (No arguments)
              44 STORE_NAME           (_on_drop)

111:          46 LOAD_CONST           (('path', 'str'))
              48 LOAD_CONST           (<Code311 code object load_file at 0x24432b1f9b0, file app.py>, line 111)
              50 MAKE_FUNCTION        (annotation)
              52 STORE_NAME           (load_file)

137:          54 LOAD_CONST           (<Code311 code object _reload_headers at 0x24432b1fac0, file app.py>, line 137)
              56 MAKE_FUNCTION        (No arguments)
              58 STORE_NAME           (_reload_headers)

146:          60 LOAD_CONST           (('return', 'list[str]'))
              62 LOAD_CONST           (<Code311 code object column_options at 0x24432b1fce0, file app.py>, line 146)
              64 MAKE_FUNCTION        (annotation)
              66 STORE_NAME           (column_options)

151:          68 LOAD_CONST           (('display', 'str', 'return', 'str'))
              70 LOAD_CONST           (<Code311 code object col_letter_from_display at 0x24432b1fdf0, file app.py>, line 151)
              72 MAKE_FUNCTION        (annotation)
              74 STORE_NAME           (col_letter_from_display)

156:          76 LOAD_NAME            (property)

157:          78 LOAD_CONST           (('return', 'str'))
              80 LOAD_CONST           (<Code311 code object sheet at 0x24432b1ff00, file app.py>, line 156)
              82 MAKE_FUNCTION        (annotation)

156:          84 PRECALL              0
              88 CALL                 0

157:          98 STORE_NAME           (sheet)

160:         100 LOAD_NAME            (property)

161:         102 LOAD_CONST           (('return', 'int'))
             104 LOAD_CONST           (<Code311 code object header_rows at 0x24432be0050, file app.py>, line 160)
             106 MAKE_FUNCTION        (annotation)

160:         108 PRECALL              0
             112 CALL                 0

161:         122 STORE_NAME           (header_rows)
             124 LOAD_CLOSURE         (__class__)
             126 COPY                 1
             128 STORE_NAME           (__classcell__)
             130 RETURN_VALUE


# Method Name:       ConditionRow
# Filename:          app.py
# Argument count:    0
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  0
# Stack size:        2
# Flags:             0x01000000 (0x1000000)
# First Line:        166
# Constants:
#    0: 'ConditionRow'
#    1: '一行条件：A列 == B列。'
#    2: <Code311 code object __init__ at 0x24432be0270, file app.py>, line 168
#    3: <Code311 code object refresh at 0x24432be0380, file app.py>, line 183
#    4: 'return'
#    5: 'tuple[str, str]'
#    6: <Code311 code object get_pair at 0x24432be0490, file app.py>, line 187
#    7: ('return', 'tuple[str, str]')
# Names:
#    0: __name__
#    1: __module__
#    2: __qualname__
#    3: __doc__
#    4: __init__
#    5: refresh
#    6: get_pair
#    7: __classcell__
# Cell variables:
#    0: __class__
               0 MAKE_CELL            (__class__)

166:           2 RESUME               0
               4 LOAD_NAME            (__name__)
               6 STORE_NAME           (__module__)
               8 LOAD_CONST           ("ConditionRow")
              10 STORE_NAME           (__qualname__)

167:          12 LOAD_CONST           ("一行条件：A列 == B列。")
              14 STORE_NAME           (__doc__)

168:          16 LOAD_CLOSURE         (__class__)
              18 BUILD_TUPLE          1
              20 LOAD_CONST           (<Code311 code object __init__ at 0x24432be0270, file app.py>, line 168)
              22 MAKE_FUNCTION        (closure)
              24 STORE_NAME           (__init__)

183:          26 LOAD_CONST           (<Code311 code object refresh at 0x24432be0380, file app.py>, line 183)
              28 MAKE_FUNCTION        (No arguments)
              30 STORE_NAME           (refresh)

187:          32 LOAD_CONST           (('return', 'tuple[str, str]'))
              34 LOAD_CONST           (<Code311 code object get_pair at 0x24432be0490, file app.py>, line 187)
              36 MAKE_FUNCTION        (annotation)
              38 STORE_NAME           (get_pair)
              40 LOAD_CLOSURE         (__class__)
              42 COPY                 1
              44 STORE_NAME           (__classcell__)
              46 RETURN_VALUE


# Method Name:       App
# Filename:          app.py
# Argument count:    0
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  0
# Stack size:        2
# Flags:             0x01000000 (0x1000000)
# First Line:        191
# Constants:
#    0: 'App'
#    1: <Code311 code object __init__ at 0x24432be06b0, file app.py>, line 192
#    2: <Code311 code object _build_style at 0x24432be07c0, file app.py>, line 208
#    3: <Code311 code object _build_ui at 0x24432be08d0, file app.py>, line 219
#    4: <Code311 code object _browse_save at 0x24432be09e0, file app.py>, line 309
#    5: <Code311 code object _on_write_mode_change at 0x24432be0af0, file app.py>, line 319
#    6: <Code311 code object _a_opts at 0x24432be0c00, file app.py>, line 327
#    7: <Code311 code object _b_opts at 0x24432be0d10, file app.py>, line 330
#    8: <Code311 code object add_condition at 0x24432be0f30, file app.py>, line 333
#    9: <Code311 code object _remove_condition at 0x24432be1040, file app.py>, line 343
#   10: <Code311 code object remove_last_condition at 0x24432be1150, file app.py>, line 348
#   11: 'return'
#   12: 'list[str]'
#   13: <Code311 code object _full_col_display at 0x24432be1370, file app.py>, line 354
#   14: 'letter'
#   15: 'str'
#   16: <Code311 code object _display_for at 0x24432be1480, file app.py>, line 365
#   17: <Code311 code object _on_file_loaded at 0x24432be17b0, file app.py>, line 372
#   18: 'MatchConfig | None'
#   19: <Code311 code object build_config at 0x24432be1ae0, file app.py>, line 394
#   20: 'busy'
#   21: 'bool'
#   22: <Code311 code object _set_busy at 0x24432be1bf0, file app.py>, line 438
#   23: <Code311 code object on_preview at 0x24432be2140, file app.py>, line 443
#   24: <Code311 code object _show_preview at 0x24432be2250, file app.py>, line 460
#   25: <Code311 code object on_run at 0x24432be28b0, file app.py>, line 470
#   26: '另存'
#   27: <Code311 code object _show_done at 0x24432be29c0, file app.py>, line 507
#   28: 'msg'
#   29: <Code311 code object _log at 0x24432be2ad0, file app.py>, line 517
#   30: ('return', 'list[str]')
#   31: ('letter', 'str', 'return', 'str')
#   32: ('return', 'MatchConfig | None')
#   33: ('busy', 'bool')
#   34: ('另存',)
#   35: ('msg', 'str')
# Names:
#    0: __name__
#    1: __module__
#    2: __qualname__
#    3: __init__
#    4: _build_style
#    5: _build_ui
#    6: _browse_save
#    7: _on_write_mode_change
#    8: _a_opts
#    9: _b_opts
#   10: add_condition
#   11: _remove_condition
#   12: remove_last_condition
#   13: _full_col_display
#   14: _display_for
#   15: _on_file_loaded
#   16: build_config
#   17: _set_busy
#   18: on_preview
#   19: _show_preview
#   20: on_run
#   21: _show_done
#   22: _log
#   23: __classcell__
# Cell variables:
#    0: __class__
               0 MAKE_CELL            (__class__)

191:           2 RESUME               0
               4 LOAD_NAME            (__name__)
               6 STORE_NAME           (__module__)
               8 LOAD_CONST           ("App")
              10 STORE_NAME           (__qualname__)

192:          12 LOAD_CLOSURE         (__class__)
              14 BUILD_TUPLE          1
              16 LOAD_CONST           (<Code311 code object __init__ at 0x24432be06b0, file app.py>, line 192)
              18 MAKE_FUNCTION        (closure)
              20 STORE_NAME           (__init__)

208:          22 LOAD_CONST           (<Code311 code object _build_style at 0x24432be07c0, file app.py>, line 208)
              24 MAKE_FUNCTION        (No arguments)
              26 STORE_NAME           (_build_style)

219:          28 LOAD_CONST           (<Code311 code object _build_ui at 0x24432be08d0, file app.py>, line 219)
              30 MAKE_FUNCTION        (No arguments)
              32 STORE_NAME           (_build_ui)

309:          34 LOAD_CONST           (<Code311 code object _browse_save at 0x24432be09e0, file app.py>, line 309)
              36 MAKE_FUNCTION        (No arguments)
              38 STORE_NAME           (_browse_save)

319:          40 LOAD_CONST           (<Code311 code object _on_write_mode_change at 0x24432be0af0, file app.py>, line 319)
              42 MAKE_FUNCTION        (No arguments)
              44 STORE_NAME           (_on_write_mode_change)

327:          46 LOAD_CONST           (<Code311 code object _a_opts at 0x24432be0c00, file app.py>, line 327)
              48 MAKE_FUNCTION        (No arguments)
              50 STORE_NAME           (_a_opts)

330:          52 LOAD_CONST           (<Code311 code object _b_opts at 0x24432be0d10, file app.py>, line 330)
              54 MAKE_FUNCTION        (No arguments)
              56 STORE_NAME           (_b_opts)

333:          58 LOAD_CONST           (<Code311 code object add_condition at 0x24432be0f30, file app.py>, line 333)
              60 MAKE_FUNCTION        (No arguments)
              62 STORE_NAME           (add_condition)

343:          64 LOAD_CONST           (<Code311 code object _remove_condition at 0x24432be1040, file app.py>, line 343)
              66 MAKE_FUNCTION        (No arguments)
              68 STORE_NAME           (_remove_condition)

348:          70 LOAD_CONST           (<Code311 code object remove_last_condition at 0x24432be1150, file app.py>, line 348)
              72 MAKE_FUNCTION        (No arguments)
              74 STORE_NAME           (remove_last_condition)

354:          76 LOAD_CONST           (('return', 'list[str]'))
              78 LOAD_CONST           (<Code311 code object _full_col_display at 0x24432be1370, file app.py>, line 354)
              80 MAKE_FUNCTION        (annotation)
              82 STORE_NAME           (_full_col_display)

365:          84 LOAD_CONST           (('letter', 'str', 'return', 'str'))
              86 LOAD_CONST           (<Code311 code object _display_for at 0x24432be1480, file app.py>, line 365)
              88 MAKE_FUNCTION        (annotation)
              90 STORE_NAME           (_display_for)

372:          92 LOAD_CONST           (<Code311 code object _on_file_loaded at 0x24432be17b0, file app.py>, line 372)
              94 MAKE_FUNCTION        (No arguments)
              96 STORE_NAME           (_on_file_loaded)

394:          98 LOAD_CONST           (('return', 'MatchConfig | None'))
             100 LOAD_CONST           (<Code311 code object build_config at 0x24432be1ae0, file app.py>, line 394)
             102 MAKE_FUNCTION        (annotation)
             104 STORE_NAME           (build_config)

438:         106 LOAD_CONST           (('busy', 'bool'))
             108 LOAD_CONST           (<Code311 code object _set_busy at 0x24432be1bf0, file app.py>, line 438)
             110 MAKE_FUNCTION        (annotation)
             112 STORE_NAME           (_set_busy)

443:         114 LOAD_CONST           (<Code311 code object on_preview at 0x24432be2140, file app.py>, line 443)
             116 MAKE_FUNCTION        (No arguments)
             118 STORE_NAME           (on_preview)

460:         120 LOAD_CONST           (<Code311 code object _show_preview at 0x24432be2250, file app.py>, line 460)
             122 MAKE_FUNCTION        (No arguments)
             124 STORE_NAME           (_show_preview)

470:         126 LOAD_CONST           (<Code311 code object on_run at 0x24432be28b0, file app.py>, line 470)
             128 MAKE_FUNCTION        (No arguments)
             130 STORE_NAME           (on_run)

507:         132 LOAD_CONST           (('另存',))
             134 LOAD_CONST           (<Code311 code object _show_done at 0x24432be29c0, file app.py>, line 507)
             136 MAKE_FUNCTION        (default)
             138 STORE_NAME           (_show_done)

517:         140 LOAD_CONST           (('msg', 'str'))
             142 LOAD_CONST           (<Code311 code object _log at 0x24432be2ad0, file app.py>, line 517)
             144 MAKE_FUNCTION        (annotation)
             146 STORE_NAME           (_log)
             148 LOAD_CLOSURE         (__class__)
             150 COPY                 1
             152 STORE_NAME           (__classcell__)
             154 RETURN_VALUE


# Method Name:       _selftest
# Filename:          app.py
# Argument count:    0
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  12
# Stack size:        13
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        522
# Constants:
#    0: 'exe 自检模式：验证依赖与匹配逻辑，结果写入日志后退出。'
#    1: 0
#    2: None
#    3: 'openpyxl'
#    4: 'FAIL '
#    5: ('TkinterDnD', 'DND_FILES')
#    6: 'OK'
#    7: 'dnd'
#    8: 'C:/Users/Administrator/Desktop/888.xlsx'
#    9: 'C:/Users/Administrator/Desktop/999.xlsx'
#   10: 'Sheet1'
#   11: '中台流转目标'
#   12: 'A'
#   13: 'B'
#   14: 'C'
#   15: 'E'
#   16: 1
#   17: 'sequential'
#   18: ('a_path', 'b_path', 'a_sheet', 'b_sheet', 'a_key_cols', 'b_key_cols', 'b_value_col', 'a_target_col', 'a_header_rows', 'b_header_rows', 'duplicate_policy')
#   19: 3
#   20: ('max_preview',)
#   21: 'matched=%d/%d'
#   22: 'stats'
#   23: 'match'
#   24: <Code311 code object <listcomp> at 0x24432be2cf0, file app.py>, line 550
#   25: 'previews'
#   26: 'sample'
#   27: 'C:/Users/Administrator/WorkBuddy/2026-11-20-22-52-20/exe_selftest_result.txt'
#   28: 'w'
#   29: 'utf-8'
#   30: ('encoding',)
#   31: False
#   32: 2
#   33: ('ensure_ascii', 'indent')
# Names:
#    0: json
#    1: openpyxl
#    2: __version__
#    3: Exception
#    4: repr
#    5: tkinterdnd2
#    6: TkinterDnD
#    7: DND_FILES
#    8: Tk
#    9: withdraw
#   10: tk
#   11: Frame
#   12: drop_target_register
#   13: destroy
#   14: MatchConfig
#   15: preview_match
#   16: matched
#   17: total_rows
#   18: open
#   19: write
#   20: dumps
# Varnames:
#	json, out, openpyxl, e, TkinterDnD, DND_FILES, r, f, cfg, res, logpath, fp
# Local variables:
#    0: json
#    1: out
#    2: openpyxl
#    3: e
#    4: TkinterDnD
#    5: DND_FILES
#    6: r
#    7: f
#    8: cfg
#    9: res
#   10: logpath
#   11: fp

522:           0 RESUME               0

524:           2 LOAD_CONST           (0)
               4 LOAD_CONST           (None)
               6 IMPORT_NAME          (json)
               8 STORE_FAST           (json)

525:          10 BUILD_MAP            0
              12 STORE_FAST           (out)

526:          14 NOP

527:          16 LOAD_CONST           (0)
              18 LOAD_CONST           (None)
              20 IMPORT_NAME          (openpyxl)
              22 STORE_FAST           (openpyxl)

528:          24 LOAD_FAST            (openpyxl)
              26 LOAD_ATTR            (__version__)
              36 LOAD_FAST            (out)
              38 LOAD_CONST           ("openpyxl")
              40 STORE_SUBSCR
              44 JUMP_FORWARD         (to 134)
              46 PUSH_EXC_INFO

529:          48 LOAD_GLOBAL          (Exception)
              60 CHECK_EXC_MATCH
              62 POP_JUMP_FORWARD_IF_FALSE (to 126)
              64 STORE_FAST           (e)

530:          66 LOAD_CONST           ("FAIL ")
              68 LOAD_GLOBAL          (NULL + repr)
              80 LOAD_FAST            (e)
              82 PRECALL              1
              86 CALL                 1
              96 BINARY_OP            (+)
             100 LOAD_FAST            (out)
             102 LOAD_CONST           ("openpyxl")
             104 STORE_SUBSCR
             108 POP_EXCEPT
             110 LOAD_CONST           (None)
             112 STORE_FAST           (e)
             114 DELETE_FAST          (e)
             116 JUMP_FORWARD         (to 134)
             118 LOAD_CONST           (None)
             120 STORE_FAST           (e)
             122 DELETE_FAST          (e)
             124 RERAISE              1

529:     >>  126 RERAISE              0
             128 COPY                 3
             130 POP_EXCEPT
             132 RERAISE              1

531:     >>  134 NOP

532:         136 LOAD_CONST           (0)
             138 LOAD_CONST           (('TkinterDnD', 'DND_FILES'))
             140 IMPORT_NAME          (tkinterdnd2)
             142 IMPORT_FROM          (TkinterDnD)
             144 STORE_FAST           (TkinterDnD)
             146 IMPORT_FROM          (DND_FILES)
             148 STORE_FAST           (DND_FILES)
             150 POP_TOP

533:         152 PUSH_NULL
             154 LOAD_FAST            (TkinterDnD)
             156 LOAD_ATTR            (Tk)
             166 PRECALL              0
             170 CALL                 0
             180 STORE_FAST           (r)
             182 LOAD_FAST            (r)
             184 LOAD_METHOD          (withdraw)
             206 PRECALL              0
             210 CALL                 0
             220 POP_TOP

534:         222 LOAD_GLOBAL          (NULL + tk)
             234 LOAD_ATTR            (Frame)
             244 LOAD_FAST            (r)
             246 PRECALL              1
             250 CALL                 1
             260 STORE_FAST           (f)
             262 LOAD_FAST            (f)
             264 LOAD_METHOD          (drop_target_register)
             286 LOAD_FAST            (DND_FILES)
             288 PRECALL              1
             292 CALL                 1
             302 POP_TOP
             304 LOAD_FAST            (r)
             306 LOAD_METHOD          (destroy)
             328 PRECALL              0
             332 CALL                 0
             342 POP_TOP

535:         344 LOAD_CONST           ("OK")
             346 LOAD_FAST            (out)
             348 LOAD_CONST           ("dnd")
             350 STORE_SUBSCR
             354 JUMP_FORWARD         (to 444)
             356 PUSH_EXC_INFO

536:         358 LOAD_GLOBAL          (Exception)
             370 CHECK_EXC_MATCH
             372 POP_JUMP_FORWARD_IF_FALSE (to 436)
             374 STORE_FAST           (e)

537:         376 LOAD_CONST           ("FAIL ")
             378 LOAD_GLOBAL          (NULL + repr)
             390 LOAD_FAST            (e)
             392 PRECALL              1
             396 CALL                 1
             406 BINARY_OP            (+)
             410 LOAD_FAST            (out)
             412 LOAD_CONST           ("dnd")
             414 STORE_SUBSCR
             418 POP_EXCEPT
             420 LOAD_CONST           (None)
             422 STORE_FAST           (e)
             424 DELETE_FAST          (e)
             426 JUMP_FORWARD         (to 444)
             428 LOAD_CONST           (None)
             430 STORE_FAST           (e)
             432 DELETE_FAST          (e)
             434 RERAISE              1

536:     >>  436 RERAISE              0
             438 COPY                 3
             440 POP_EXCEPT
             442 RERAISE              1

538:     >>  444 NOP

539:         446 LOAD_GLOBAL          (NULL + MatchConfig)

540:         458 LOAD_CONST           ("C:/Users/Administrator/Desktop/888.xlsx")

541:         460 LOAD_CONST           ("C:/Users/Administrator/Desktop/999.xlsx")

542:         462 LOAD_CONST           ("Sheet1")
             464 LOAD_CONST           ("中台流转目标")

543:         466 LOAD_CONST           ("A")
             468 LOAD_CONST           ("B")
             470 BUILD_LIST           2
             472 LOAD_CONST           ("C")
             474 LOAD_CONST           ("B")
             476 BUILD_LIST           2

544:         478 LOAD_CONST           ("E")
             480 LOAD_CONST           ("C")

545:         482 LOAD_CONST           (1)
             484 LOAD_CONST           (1)

546:         486 LOAD_CONST           ("sequential")

539:         488 KW_NAMES             (('a_path', 'b_path', 'a_sheet', 'b_sheet', 'a_key_cols', 'b_key_cols', 'b_value_col', 'a_target_col', 'a_header_rows', 'b_header_rows', 'duplicate_policy'))
             490 PRECALL              11
             494 CALL                 11
             504 STORE_FAST           (cfg)

548:         506 LOAD_GLOBAL          (NULL + preview_match)
             518 LOAD_FAST            (cfg)
             520 LOAD_CONST           (3)
             522 KW_NAMES             (('max_preview',))
             524 PRECALL              2
             528 CALL                 2
             538 STORE_FAST           (res)

549:         540 LOAD_CONST           ("matched=%d/%d")
             542 LOAD_FAST            (res)
             544 LOAD_CONST           ("stats")
             546 BINARY_SUBSCR
             556 LOAD_ATTR            (matched)
             566 LOAD_FAST            (res)
             568 LOAD_CONST           ("stats")
             570 BINARY_SUBSCR
             580 LOAD_ATTR            (total_rows)
             590 BUILD_TUPLE          2
             592 BINARY_OP            (%)
             596 LOAD_FAST            (out)
             598 LOAD_CONST           ("match")
             600 STORE_SUBSCR

550:         604 LOAD_CONST           (<Code311 code object <listcomp> at 0x24432be2cf0, file app.py>, line 550)
             606 MAKE_FUNCTION        (No arguments)
             608 LOAD_FAST            (res)
             610 LOAD_CONST           ("previews")
             612 BINARY_SUBSCR
             622 LOAD_CONST           (None)
             624 LOAD_CONST           (3)
             626 BUILD_SLICE          2
             628 BINARY_SUBSCR
             638 GET_ITER
             640 PRECALL              0
             644 CALL                 0
             654 LOAD_FAST            (out)
             656 LOAD_CONST           ("sample")
             658 STORE_SUBSCR
             662 JUMP_FORWARD         (to 752)
             664 PUSH_EXC_INFO

551:         666 LOAD_GLOBAL          (Exception)
             678 CHECK_EXC_MATCH
             680 POP_JUMP_FORWARD_IF_FALSE (to 744)
             682 STORE_FAST           (e)

552:         684 LOAD_CONST           ("FAIL ")
             686 LOAD_GLOBAL          (NULL + repr)
             698 LOAD_FAST            (e)
             700 PRECALL              1
             704 CALL                 1
             714 BINARY_OP            (+)
             718 LOAD_FAST            (out)
             720 LOAD_CONST           ("match")
             722 STORE_SUBSCR
             726 POP_EXCEPT
             728 LOAD_CONST           (None)
             730 STORE_FAST           (e)
             732 DELETE_FAST          (e)
             734 JUMP_FORWARD         (to 752)
             736 LOAD_CONST           (None)
             738 STORE_FAST           (e)
             740 DELETE_FAST          (e)
             742 RERAISE              1

551:     >>  744 RERAISE              0
             746 COPY                 3
             748 POP_EXCEPT
             750 RERAISE              1

553:     >>  752 LOAD_CONST           ("C:/Users/Administrator/WorkBuddy/2026-11-20-22-52-20/exe_selftest_result.txt")
             754 STORE_FAST           (logpath)

554:         756 LOAD_GLOBAL          (NULL + open)
             768 LOAD_FAST            (logpath)
             770 LOAD_CONST           ("w")
             772 LOAD_CONST           ("utf-8")
             774 KW_NAMES             (('encoding',))
             776 PRECALL              3
             780 CALL                 3
             790 BEFORE_WITH
             792 STORE_FAST           (fp)

555:         794 LOAD_FAST            (fp)
             796 LOAD_METHOD          (write)
             818 LOAD_FAST            (json)
             820 LOAD_METHOD          (dumps)
             842 LOAD_FAST            (out)
             844 LOAD_CONST           (False)
             846 LOAD_CONST           (2)
             848 KW_NAMES             (('ensure_ascii', 'indent'))
             850 PRECALL              3
             854 CALL                 3
             864 PRECALL              1
             868 CALL                 1
             878 POP_TOP

554:         880 LOAD_CONST           (None)
             882 LOAD_CONST           (None)
             884 LOAD_CONST           (None)
             886 PRECALL              2
             890 CALL                 2
             900 POP_TOP
             902 LOAD_CONST           (None)
             904 RETURN_VALUE
             906 PUSH_EXC_INFO
             908 WITH_EXCEPT_START
             910 POP_JUMP_FORWARD_IF_TRUE (to 920)
             912 RERAISE              2
             914 COPY                 3
             916 POP_EXCEPT
             918 RERAISE              1
         >>  920 POP_TOP
             922 POP_EXCEPT
             924 POP_TOP
             926 POP_TOP
             928 LOAD_CONST           (None)
             930 RETURN_VALUE

ExceptionTable:
  16 to 42 -> 46 [0]
  46 to 64 -> 128 [1] lasti
  66 to 106 -> 118 [1] lasti
  118 to 126 -> 128 [1] lasti
  136 to 352 -> 356 [0]
  356 to 374 -> 438 [1] lasti
  376 to 416 -> 428 [1] lasti
  428 to 436 -> 438 [1] lasti
  446 to 660 -> 664 [0]
  664 to 682 -> 746 [1] lasti
  684 to 724 -> 736 [1] lasti
  736 to 744 -> 746 [1] lasti
  792 to 878 -> 906 [1] lasti
  906 to 912 -> 914 [3] lasti
  920 to 920 -> 914 [3] lasti

# Method Name:       main
# Filename:          app.py
# Argument count:    0
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  1
# Stack size:        2
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        558
# Constants:
#    0: None
#    1: '--selftest'
# Names:
#    0: sys
#    1: argv
#    2: _selftest
#    3: App
#    4: mainloop
# Varnames:
#	app
# Local variables:
#    0: app

558:           0 RESUME               0

559:           2 LOAD_CONST           ("--selftest")
               4 LOAD_GLOBAL          (sys)
              16 LOAD_ATTR            (argv)
              26 CONTAINS_OP          (in)
              28 POP_JUMP_FORWARD_IF_FALSE (to 62)

560:          30 LOAD_GLOBAL          (NULL + _selftest)
              42 PRECALL              0
              46 CALL                 0
              56 POP_TOP

561:          58 LOAD_CONST           (None)
              60 RETURN_VALUE

562:     >>   62 LOAD_GLOBAL          (NULL + App)
              74 PRECALL              0
              78 CALL                 0
              88 STORE_FAST           (app)

563:          90 LOAD_FAST            (app)
              92 LOAD_METHOD          (mainloop)
             114 PRECALL              0
             118 CALL                 0
             128 POP_TOP
             130 LOAD_CONST           (None)
             132 RETURN_VALUE


# Method Name:       <listcomp>
# Filename:          app.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  2
# Stack size:        5
# Flags:             0x01000013 (0x1000000 | NESTED | NEWLOCALS | OPTIMIZED)
# First Line:        57
# Constants:
#    0: '"'
# Names:
#    0: strip
# Varnames:
#	.0, p
# Positional arguments:
#	.0
# Local variables:
#    1: p

 57:           0 RESUME               0
               2 BUILD_LIST           0
               4 LOAD_FAST            (.0)
               6 FOR_ITER             (to 94)
               8 STORE_FAST           (p)
              10 LOAD_FAST            (p)
              12 LOAD_METHOD          (strip)
              34 PRECALL              0
              38 CALL                 0
              48 POP_JUMP_BACKWARD_IF_FALSE (to 6)
              50 LOAD_FAST            (p)
              52 LOAD_METHOD          (strip)
              74 LOAD_CONST           ('"')
              76 PRECALL              1
              80 CALL                 1
              90 LIST_APPEND          2
              92 JUMP_BACKWARD        (to 6)
         >>   94 RETURN_VALUE


# Method Name:       __init__
# Filename:          app.py
# Argument count:    5
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  5
# Stack size:        5
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        63
# Constants:
#    0: None
#    1: 10
#    2: ('text', 'padding')
#    3: ''
# Names:
#    0: super
#    1: __init__
#    2: role
#    3: path
#    4: on_file_loaded
#    5: headers
#    6: tk
#    7: StringVar
#    8: sheet_var
#    9: _build
# Varnames:
#	self, master, title, role, on_file_loaded
# Positional arguments:
#	self, master, title, role, on_file_loaded
# Free variables:
#    0: __class__
               0 COPY_FREE_VARS       1

 63:           2 RESUME               0

 64:           4 LOAD_GLOBAL          (NULL + super)
              16 PRECALL              0
              20 CALL                 0
              30 LOAD_METHOD          (__init__)
              52 LOAD_FAST            (master)
              54 LOAD_FAST            (title)
              56 LOAD_CONST           (10)
              58 KW_NAMES             (('text', 'padding'))
              60 PRECALL              3
              64 CALL                 3
              74 POP_TOP

 65:          76 LOAD_FAST            (role)
              78 LOAD_FAST            (self)
              80 STORE_ATTR           (role)

 66:          90 LOAD_CONST           ("")
              92 LOAD_FAST            (self)
              94 STORE_ATTR           (path)

 67:         104 LOAD_FAST            (on_file_loaded)
             106 LOAD_FAST            (self)
             108 STORE_ATTR           (on_file_loaded)

 68:         118 BUILD_LIST           0
             120 LOAD_FAST            (self)
             122 STORE_ATTR           (headers)

 69:         132 LOAD_GLOBAL          (NULL + tk)
             144 LOAD_ATTR            (StringVar)
             154 PRECALL              0
             158 CALL                 0
             168 LOAD_FAST            (self)
             170 STORE_ATTR           (sheet_var)

 71:         180 LOAD_FAST            (self)
             182 LOAD_METHOD          (_build)
             204 PRECALL              0
             208 CALL                 0
             218 POP_TOP
             220 LOAD_CONST           (None)
             222 RETURN_VALUE


# Method Name:       _build
# Filename:          app.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  3
# Stack size:        11
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        73
# Constants:
#    0: None
#    1: '把 Excel 拖到这里\n或点击下方【浏览】选择文件'
#    2: '#f5f7fa'
#    3: '#5b6b7f'
#    4: ('Microsoft YaHei UI', 10)
#    5: 'groove'
#    6: 2
#    7: 3
#    8: 'center'
#    9: ('text', 'bg', 'fg', 'font', 'relief', 'bd', 'height', 'anchor')
#   10: (0, 8)
#   11: ('fill', 'pady')
#   12: '<<Drop>>'
#   13: 4
#   14: '未选择文件'
#   15: ('value',)
#   16: 'readonly'
#   17: ('textvariable', 'state')
#   18: True
#   19: (0, 6)
#   20: ('side', 'fill', 'expand', 'padx')
#   21: '浏览…'
#   22: 8
#   23: ('text', 'command', 'width')
#   24: ('side',)
#   25: '工作表:'
#   26: ('text',)
#   27: 30
#   28: ('textvariable', 'state', 'width')
#   29: (4, 12)
#   30: ('side', 'padx')
#   31: '<<ComboboxSelected>>'
#   32: <Code311 code object <lambda> at 0x24432b81940, file app.py>, line 96
# Names:
#    0: tk
#    1: Label
#    2: drop_lbl
#    3: pack
#    4: X
#    5: DND_AVAILABLE
#    6: drop_target_register
#    7: DND_FILES
#    8: dnd_bind
#    9: _on_drop
#   10: ttk
#   11: Frame
#   12: StringVar
#   13: path_var
#   14: Entry
#   15: LEFT
#   16: Button
#   17: _browse
#   18: Combobox
#   19: sheet_var
#   20: sheet_combo
#   21: bind
# Varnames:
#	self, row, row2
# Positional arguments:
#	self
# Local variables:
#    1: row
#    2: row2
# Cell variables:
#    0: self
               0 MAKE_CELL            (self)

 73:           2 RESUME               0

 75:           4 LOAD_GLOBAL          (NULL + tk)
              16 LOAD_ATTR            (Label)

 76:          26 LOAD_DEREF           (self)
              28 LOAD_CONST           ("把 Excel 拖到这里\n或点击下方【浏览】选择文件")

 77:          30 LOAD_CONST           ("#f5f7fa")
              32 LOAD_CONST           ("#5b6b7f")
              34 LOAD_CONST           (('Microsoft YaHei UI', 10))

 78:          36 LOAD_CONST           ("groove")
              38 LOAD_CONST           (2)
              40 LOAD_CONST           (3)
              42 LOAD_CONST           ("center")

 75:          44 KW_NAMES             (('text', 'bg', 'fg', 'font', 'relief', 'bd', 'height', 'anchor'))
              46 PRECALL              9
              50 CALL                 9
              60 LOAD_DEREF           (self)
              62 STORE_ATTR           (drop_lbl)

 80:          72 LOAD_DEREF           (self)
              74 LOAD_ATTR            (drop_lbl)
              84 LOAD_METHOD          (pack)
             106 LOAD_GLOBAL          (tk)
             118 LOAD_ATTR            (X)
             128 LOAD_CONST           ((0, 8))
             130 KW_NAMES             (('fill', 'pady'))
             132 PRECALL              2
             136 CALL                 2
             146 POP_TOP

 81:         148 LOAD_GLOBAL          (DND_AVAILABLE)
             160 POP_JUMP_FORWARD_IF_FALSE (to 288)

 82:         162 LOAD_DEREF           (self)
             164 LOAD_ATTR            (drop_lbl)
             174 LOAD_METHOD          (drop_target_register)
             196 LOAD_GLOBAL          (DND_FILES)
             208 PRECALL              1
             212 CALL                 1
             222 POP_TOP

 83:         224 LOAD_DEREF           (self)
             226 LOAD_ATTR            (drop_lbl)
             236 LOAD_METHOD          (dnd_bind)
             258 LOAD_CONST           ("<<Drop>>")
             260 LOAD_DEREF           (self)
             262 LOAD_ATTR            (_on_drop)
             272 PRECALL              2
             276 CALL                 2
             286 POP_TOP

 85:     >>  288 LOAD_GLOBAL          (NULL + ttk)
             300 LOAD_ATTR            (Frame)
             310 LOAD_DEREF           (self)
             312 PRECALL              1
             316 CALL                 1
             326 STORE_FAST           (row)

 86:         328 LOAD_FAST            (row)
             330 LOAD_METHOD          (pack)
             352 LOAD_GLOBAL          (tk)
             364 LOAD_ATTR            (X)
             374 LOAD_CONST           (4)
             376 KW_NAMES             (('fill', 'pady'))
             378 PRECALL              2
             382 CALL                 2
             392 POP_TOP

 87:         394 LOAD_GLOBAL          (NULL + tk)
             406 LOAD_ATTR            (StringVar)
             416 LOAD_CONST           ("未选择文件")
             418 KW_NAMES             (('value',))
             420 PRECALL              1
             424 CALL                 1
             434 LOAD_DEREF           (self)
             436 STORE_ATTR           (path_var)

 88:         446 LOAD_GLOBAL          (NULL + ttk)
             458 LOAD_ATTR            (Entry)
             468 LOAD_FAST            (row)
             470 LOAD_DEREF           (self)
             472 LOAD_ATTR            (path_var)
             482 LOAD_CONST           ("readonly")
             484 KW_NAMES             (('textvariable', 'state'))
             486 PRECALL              3
             490 CALL                 3
             500 LOAD_METHOD          (pack)
             522 LOAD_GLOBAL          (tk)
             534 LOAD_ATTR            (LEFT)
             544 LOAD_GLOBAL          (tk)
             556 LOAD_ATTR            (X)
             566 LOAD_CONST           (True)
             568 LOAD_CONST           ((0, 6))
             570 KW_NAMES             (('side', 'fill', 'expand', 'padx'))
             572 PRECALL              4
             576 CALL                 4
             586 POP_TOP

 89:         588 LOAD_GLOBAL          (NULL + ttk)
             600 LOAD_ATTR            (Button)
             610 LOAD_FAST            (row)
             612 LOAD_CONST           ("浏览…")
             614 LOAD_DEREF           (self)
             616 LOAD_ATTR            (_browse)
             626 LOAD_CONST           (8)
             628 KW_NAMES             (('text', 'command', 'width'))
             630 PRECALL              4
             634 CALL                 4
             644 LOAD_METHOD          (pack)
             666 LOAD_GLOBAL          (tk)
             678 LOAD_ATTR            (LEFT)
             688 KW_NAMES             (('side',))
             690 PRECALL              1
             694 CALL                 1
             704 POP_TOP

 91:         706 LOAD_GLOBAL          (NULL + ttk)
             718 LOAD_ATTR            (Frame)
             728 LOAD_DEREF           (self)
             730 PRECALL              1
             734 CALL                 1
             744 STORE_FAST           (row2)

 92:         746 LOAD_FAST            (row2)
             748 LOAD_METHOD          (pack)
             770 LOAD_GLOBAL          (tk)
             782 LOAD_ATTR            (X)
             792 LOAD_CONST           (4)
             794 KW_NAMES             (('fill', 'pady'))
             796 PRECALL              2
             800 CALL                 2
             810 POP_TOP

 93:         812 LOAD_GLOBAL          (NULL + ttk)
             824 LOAD_ATTR            (Label)
             834 LOAD_FAST            (row2)
             836 LOAD_CONST           ("工作表:")
             838 KW_NAMES             (('text',))
             840 PRECALL              2
             844 CALL                 2
             854 LOAD_METHOD          (pack)
             876 LOAD_GLOBAL          (tk)
             888 LOAD_ATTR            (LEFT)
             898 KW_NAMES             (('side',))
             900 PRECALL              1
             904 CALL                 1
             914 POP_TOP

 94:         916 LOAD_GLOBAL          (NULL + ttk)
             928 LOAD_ATTR            (Combobox)
             938 LOAD_FAST            (row2)
             940 LOAD_DEREF           (self)
             942 LOAD_ATTR            (sheet_var)
             952 LOAD_CONST           ("readonly")
             954 LOAD_CONST           (30)
             956 KW_NAMES             (('textvariable', 'state', 'width'))
             958 PRECALL              4
             962 CALL                 4
             972 LOAD_DEREF           (self)
             974 STORE_ATTR           (sheet_combo)

 95:         984 LOAD_DEREF           (self)
             986 LOAD_ATTR            (sheet_combo)
             996 LOAD_METHOD          (pack)
            1018 LOAD_GLOBAL          (tk)
            1030 LOAD_ATTR            (LEFT)
            1040 LOAD_CONST           ((4, 12))
            1042 KW_NAMES             (('side', 'padx'))
            1044 PRECALL              2
            1048 CALL                 2
            1058 POP_TOP

 96:        1060 LOAD_DEREF           (self)
            1062 LOAD_ATTR            (sheet_combo)
            1072 LOAD_METHOD          (bind)
            1094 LOAD_CONST           ("<<ComboboxSelected>>")
            1096 LOAD_CLOSURE         (self)
            1098 BUILD_TUPLE          1
            1100 LOAD_CONST           (<Code311 code object <lambda> at 0x24432b81940, file app.py>, line 96)
            1102 MAKE_FUNCTION        (closure)
            1104 PRECALL              2
            1108 CALL                 2
            1118 POP_TOP
            1120 LOAD_CONST           (None)
            1122 RETURN_VALUE


# Method Name:       _browse
# Filename:          app.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  2
# Stack size:        5
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        98
# Constants:
#    0: None
#    1: '选择'
#    2: ('Excel 文件', '*.xlsx;*.xlsm;*.xltx;*.xltm')
#    3: ('所有文件', '*.*')
#    4: ('title', 'filetypes')
# Names:
#    0: filedialog
#    1: askopenfilename
#    2: role
#    3: load_file
# Varnames:
#	self, p
# Positional arguments:
#	self
# Local variables:
#    1: p

 98:           0 RESUME               0

 99:           2 LOAD_GLOBAL          (NULL + filedialog)
              14 LOAD_ATTR            (askopenfilename)

100:          24 LOAD_CONST           ("选择")
              26 LOAD_FAST            (self)
              28 LOAD_ATTR            (role)
              38 FORMAT_VALUE         0
              40 BUILD_STRING         2

101:          42 LOAD_CONST           (('Excel 文件', '*.xlsx;*.xlsm;*.xltx;*.xltm'))
              44 LOAD_CONST           (('所有文件', '*.*'))
              46 BUILD_LIST           2

 99:          48 KW_NAMES             (('title', 'filetypes'))
              50 PRECALL              2
              54 CALL                 2
              64 STORE_FAST           (p)

103:          66 LOAD_FAST            (p)
              68 POP_JUMP_FORWARD_IF_FALSE (to 116)

104:          70 LOAD_FAST            (self)
              72 LOAD_METHOD          (load_file)
              94 LOAD_FAST            (p)
              96 PRECALL              1
             100 CALL                 1
             110 POP_TOP
             112 LOAD_CONST           (None)
             114 RETURN_VALUE

103:     >>  116 LOAD_CONST           (None)
             118 RETURN_VALUE


# Method Name:       _on_drop
# Filename:          app.py
# Argument count:    2
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  3
# Stack size:        4
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        106
# Constants:
#    0: None
#    1: 0
# Names:
#    0: clean_dnd_path
#    1: data
#    2: load_file
# Varnames:
#	self, event, paths
# Positional arguments:
#	self, event
# Local variables:
#    2: paths

106:           0 RESUME               0

107:           2 LOAD_GLOBAL          (NULL + clean_dnd_path)
              14 LOAD_FAST            (event)
              16 LOAD_ATTR            (data)
              26 PRECALL              1
              30 CALL                 1
              40 STORE_FAST           (paths)

108:          42 LOAD_FAST            (paths)
              44 POP_JUMP_FORWARD_IF_FALSE (to 104)

109:          46 LOAD_FAST            (self)
              48 LOAD_METHOD          (load_file)
              70 LOAD_FAST            (paths)
              72 LOAD_CONST           (0)
              74 BINARY_SUBSCR
              84 PRECALL              1
              88 CALL                 1
              98 POP_TOP
             100 LOAD_CONST           (None)
             102 RETURN_VALUE

108:     >>  104 LOAD_CONST           (None)
             106 RETURN_VALUE


# Method Name:       load_file
# Filename:          app.py
# Argument count:    2
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  6
# Stack size:        6
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        111
# Constants:
#    0: None
#    1: '提示'
#    2: '文件不存在：\n'
#    3: '格式不支持'
#    4: '请选择 .xlsx / .xlsm 等 Excel 文件。'
#    5: '读取失败'
#    6: '无法读取该 Excel：\n'
#    7: '已载入：'
#    8: '#1f7a4d'
#    9: ('text', 'fg')
#   10: 'values'
#   11: 0
#   12: ('中台流转目标', 'Sheet1', 'Sheet2', '数据表')
# Names:
#    0: os
#    1: path
#    2: isfile
#    3: messagebox
#    4: showwarning
#    5: is_excel
#    6: list_sheets
#    7: Exception
#    8: showerror
#    9: path_var
#   10: set
#   11: basename
#   12: drop_lbl
#   13: config
#   14: sheet_combo
#   15: sheet_var
#   16: _reload_headers
#   17: on_file_loaded
# Varnames:
#	self, path, sheets, e, default, prefer
# Positional arguments:
#	self, path
# Local variables:
#    2: sheets
#    3: e
#    4: default
#    5: prefer

111:           0 RESUME               0

112:           2 LOAD_GLOBAL          (os)
              14 LOAD_ATTR            (path)
              24 LOAD_METHOD          (isfile)
              46 LOAD_FAST            (path)
              48 PRECALL              1
              52 CALL                 1
              62 POP_JUMP_FORWARD_IF_TRUE (to 116)

113:          64 LOAD_GLOBAL          (NULL + messagebox)
              76 LOAD_ATTR            (showwarning)
              86 LOAD_CONST           ("提示")
              88 LOAD_CONST           ("文件不存在：\n")
              90 LOAD_FAST            (path)
              92 FORMAT_VALUE         0
              94 BUILD_STRING         2
              96 PRECALL              2
             100 CALL                 2
             110 POP_TOP

114:         112 LOAD_CONST           (None)
             114 RETURN_VALUE

115:     >>  116 LOAD_GLOBAL          (NULL + is_excel)
             128 LOAD_FAST            (path)
             130 PRECALL              1
             134 CALL                 1
             144 POP_JUMP_FORWARD_IF_TRUE (to 192)

116:         146 LOAD_GLOBAL          (NULL + messagebox)
             158 LOAD_ATTR            (showwarning)
             168 LOAD_CONST           ("格式不支持")
             170 LOAD_CONST           ("请选择 .xlsx / .xlsm 等 Excel 文件。")
             172 PRECALL              2
             176 CALL                 2
             186 POP_TOP

117:         188 LOAD_CONST           (None)
             190 RETURN_VALUE

118:     >>  192 NOP

119:         194 LOAD_GLOBAL          (NULL + list_sheets)
             206 LOAD_FAST            (path)
             208 PRECALL              1
             212 CALL                 1
             222 STORE_FAST           (sheets)
             224 JUMP_FORWARD         (to 322)
             226 PUSH_EXC_INFO

120:         228 LOAD_GLOBAL          (Exception)
             240 CHECK_EXC_MATCH
             242 POP_JUMP_FORWARD_IF_FALSE (to 314)
             244 STORE_FAST           (e)

121:         246 LOAD_GLOBAL          (NULL + messagebox)
             258 LOAD_ATTR            (showerror)
             268 LOAD_CONST           ("读取失败")
             270 LOAD_CONST           ("无法读取该 Excel：\n")
             272 LOAD_FAST            (e)
             274 FORMAT_VALUE         0
             276 BUILD_STRING         2
             278 PRECALL              2
             282 CALL                 2
             292 POP_TOP

122:         294 POP_EXCEPT
             296 LOAD_CONST           (None)
             298 STORE_FAST           (e)
             300 DELETE_FAST          (e)
             302 LOAD_CONST           (None)
             304 RETURN_VALUE
             306 LOAD_CONST           (None)
             308 STORE_FAST           (e)
             310 DELETE_FAST          (e)
             312 RERAISE              1

120:     >>  314 RERAISE              0
             316 COPY                 3
             318 POP_EXCEPT
             320 RERAISE              1

123:     >>  322 LOAD_FAST            (path)
             324 LOAD_FAST            (self)
             326 STORE_ATTR           (path)

124:         336 LOAD_FAST            (self)
             338 LOAD_ATTR            (path_var)
             348 LOAD_METHOD          (set)
             370 LOAD_GLOBAL          (os)
             382 LOAD_ATTR            (path)
             392 LOAD_METHOD          (basename)
             414 LOAD_FAST            (path)
             416 PRECALL              1
             420 CALL                 1
             430 PRECALL              1
             434 CALL                 1
             444 POP_TOP

125:         446 LOAD_FAST            (self)
             448 LOAD_ATTR            (drop_lbl)
             458 LOAD_METHOD          (config)
             480 LOAD_CONST           ("已载入：")
             482 LOAD_GLOBAL          (os)
             494 LOAD_ATTR            (path)
             504 LOAD_METHOD          (basename)
             526 LOAD_FAST            (path)
             528 PRECALL              1
             532 CALL                 1
             542 FORMAT_VALUE         0
             544 BUILD_STRING         2
             546 LOAD_CONST           ("#1f7a4d")
             548 KW_NAMES             (('text', 'fg'))
             550 PRECALL              2
             554 CALL                 2
             564 POP_TOP

126:         566 LOAD_FAST            (sheets)
             568 LOAD_FAST            (self)
             570 LOAD_ATTR            (sheet_combo)
             580 LOAD_CONST           ("values")
             582 STORE_SUBSCR

128:         586 LOAD_FAST            (sheets)
             588 LOAD_CONST           (0)
             590 BINARY_SUBSCR
             600 STORE_FAST           (default)

129:         602 LOAD_CONST           (('中台流转目标', 'Sheet1', 'Sheet2', '数据表'))
             604 GET_ITER
             606 FOR_ITER             (to 628)
             608 STORE_FAST           (prefer)

130:         610 LOAD_FAST            (prefer)
             612 LOAD_FAST            (sheets)
             614 CONTAINS_OP          (in)
             616 POP_JUMP_FORWARD_IF_FALSE (to 626)

131:         618 LOAD_FAST            (prefer)
             620 STORE_FAST           (default)

132:         622 POP_TOP
             624 JUMP_FORWARD         (to 628)

130:     >>  626 JUMP_BACKWARD        (to 606)

133:     >>  628 LOAD_FAST            (self)
             630 LOAD_ATTR            (sheet_var)
             640 LOAD_METHOD          (set)
             662 LOAD_FAST            (default)
             664 PRECALL              1
             668 CALL                 1
             678 POP_TOP

134:         680 LOAD_FAST            (self)
             682 LOAD_METHOD          (_reload_headers)
             704 PRECALL              0
             708 CALL                 0
             718 POP_TOP

135:         720 LOAD_FAST            (self)
             722 LOAD_METHOD          (on_file_loaded)
             744 LOAD_FAST            (self)
             746 PRECALL              1
             750 CALL                 1
             760 POP_TOP
             762 LOAD_CONST           (None)
             764 RETURN_VALUE

ExceptionTable:
  194 to 222 -> 226 [0]
  226 to 244 -> 316 [1] lasti
  246 to 292 -> 306 [1] lasti
  306 to 314 -> 316 [1] lasti

# Method Name:       _reload_headers
# Filename:          app.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  1
# Stack size:        5
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        137
# Constants:
#    0: None
#    1: 5
#    2: ('scan_rows',)
# Names:
#    0: path
#    1: sheet_var
#    2: get
#    3: headers
#    4: read_headers
#    5: Exception
# Varnames:
#	self
# Positional arguments:
#	self

137:           0 RESUME               0

138:           2 LOAD_FAST            (self)
               4 LOAD_ATTR            (path)
              14 POP_JUMP_FORWARD_IF_FALSE (to 66)
              16 LOAD_FAST            (self)
              18 LOAD_ATTR            (sheet_var)
              28 LOAD_METHOD          (get)
              50 PRECALL              0
              54 CALL                 0
              64 POP_JUMP_FORWARD_IF_TRUE (to 84)

139:     >>   66 BUILD_LIST           0
              68 LOAD_FAST            (self)
              70 STORE_ATTR           (headers)

140:          80 LOAD_CONST           (None)
              82 RETURN_VALUE

141:     >>   84 NOP

142:          86 LOAD_GLOBAL          (NULL + read_headers)
              98 LOAD_FAST            (self)
             100 LOAD_ATTR            (path)
             110 LOAD_FAST            (self)
             112 LOAD_ATTR            (sheet_var)
             122 LOAD_METHOD          (get)
             144 PRECALL              0
             148 CALL                 0
             158 LOAD_CONST           (5)
             160 KW_NAMES             (('scan_rows',))
             162 PRECALL              3
             166 CALL                 3
             176 LOAD_FAST            (self)
             178 STORE_ATTR           (headers)
             188 LOAD_CONST           (None)
             190 RETURN_VALUE
             192 PUSH_EXC_INFO

143:         194 LOAD_GLOBAL          (Exception)
             206 CHECK_EXC_MATCH
             208 POP_JUMP_FORWARD_IF_FALSE (to 232)
             210 POP_TOP

144:         212 BUILD_LIST           0
             214 LOAD_FAST            (self)
             216 STORE_ATTR           (headers)
             226 POP_EXCEPT
             228 LOAD_CONST           (None)
             230 RETURN_VALUE

143:     >>  232 RERAISE              0
             234 COPY                 3
             236 POP_EXCEPT
             238 RERAISE              1

ExceptionTable:
  86 to 186 -> 192 [0]
  192 to 224 -> 234 [1] lasti
  232 to 232 -> 234 [1] lasti

# Method Name:       column_options
# Filename:          app.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  1
# Stack size:        2
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        146
# Constants:
#    0: "显示形如 'A（电池整治）'：列字母 + 该列第一个非空值。\n        read_headers 固定扫描前5行取首个非空文本，避免首行为空时括号空白。"
#    1: <Code311 code object <listcomp> at 0x24432b1fbd0, file app.py>, line 149
# Names:
#    0: headers
# Varnames:
#	self
# Positional arguments:
#	self

146:           0 RESUME               0

149:           2 LOAD_CONST           (<Code311 code object <listcomp> at 0x24432b1fbd0, file app.py>, line 149)
               4 MAKE_FUNCTION        (No arguments)
               6 LOAD_FAST            (self)
               8 LOAD_ATTR            (headers)
              18 GET_ITER
              20 PRECALL              0
              24 CALL                 0
              34 RETURN_VALUE


# Method Name:       col_letter_from_display
# Filename:          app.py
# Argument count:    2
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  2
# Stack size:        3
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        151
# Constants:
#    0: None
#    1: ''
#    2: '（'
#    3: 0
#    4: '('
# Names:
#    0: split
#    1: strip
# Varnames:
#	self, display
# Positional arguments:
#	self, display

151:           0 RESUME               0

152:           2 LOAD_FAST            (display)
               4 POP_JUMP_FORWARD_IF_TRUE (to 10)

153:           6 LOAD_CONST           ("")
               8 RETURN_VALUE

154:     >>   10 LOAD_FAST            (display)
              12 LOAD_METHOD          (split)
              34 LOAD_CONST           ("（")
              36 PRECALL              1
              40 CALL                 1
              50 LOAD_CONST           (0)
              52 BINARY_SUBSCR
              62 LOAD_METHOD          (split)
              84 LOAD_CONST           ("(")
              86 PRECALL              1
              90 CALL                 1
             100 LOAD_CONST           (0)
             102 BINARY_SUBSCR
             112 LOAD_METHOD          (strip)
             134 PRECALL              0
             138 CALL                 0
             148 RETURN_VALUE


# Method Name:       sheet
# Filename:          app.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  1
# Stack size:        2
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        156
# Constants:
#    0: None
# Names:
#    0: sheet_var
#    1: get
# Varnames:
#	self
# Positional arguments:
#	self

156:           0 RESUME               0

158:           2 LOAD_FAST            (self)
               4 LOAD_ATTR            (sheet_var)
              14 LOAD_METHOD          (get)
              36 PRECALL              0
              40 CALL                 0
              50 RETURN_VALUE


# Method Name:       header_rows
# Filename:          app.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  1
# Stack size:        1
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        160
# Constants:
#    0: None
#    1: 0
# Varnames:
#	self
# Positional arguments:
#	self

160:           0 RESUME               0

163:           2 LOAD_CONST           (0)
               4 RETURN_VALUE


# Method Name:       __init__
# Filename:          app.py
# Argument count:    5
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  5
# Stack size:        6
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        168
# Constants:
#    0: None
#    1: 2
#    2: ('padding',)
#    3: '条件'
#    4: ('text',)
#    5: ('side',)
#    6: 'readonly'
#    7: 24
#    8: ('textvariable', 'state', 'width')
#    9: 4
#   10: ('side', 'padx')
#   11: '＝'
#   12: '✕'
#   13: 3
#   14: ('text', 'width', 'command')
# Names:
#    0: super
#    1: __init__
#    2: a_opts_getter
#    3: b_opts_getter
#    4: tk
#    5: StringVar
#    6: a_var
#    7: b_var
#    8: ttk
#    9: Label
#   10: pack
#   11: LEFT
#   12: Combobox
#   13: a_combo
#   14: b_combo
#   15: Button
# Varnames:
#	self, master, a_opts_getter, b_opts_getter, on_remove
# Positional arguments:
#	self, master, a_opts_getter, b_opts_getter, on_remove
# Free variables:
#    0: __class__
               0 COPY_FREE_VARS       1

168:           2 RESUME               0

169:           4 LOAD_GLOBAL          (NULL + super)
              16 PRECALL              0
              20 CALL                 0
              30 LOAD_METHOD          (__init__)
              52 LOAD_FAST            (master)
              54 LOAD_CONST           (2)
              56 KW_NAMES             (('padding',))
              58 PRECALL              2
              62 CALL                 2
              72 POP_TOP

170:          74 LOAD_FAST            (a_opts_getter)
              76 LOAD_FAST            (self)
              78 STORE_ATTR           (a_opts_getter)

171:          88 LOAD_FAST            (b_opts_getter)
              90 LOAD_FAST            (self)
              92 STORE_ATTR           (b_opts_getter)

172:         102 LOAD_GLOBAL          (NULL + tk)
             114 LOAD_ATTR            (StringVar)
             124 PRECALL              0
             128 CALL                 0
             138 LOAD_FAST            (self)
             140 STORE_ATTR           (a_var)

173:         150 LOAD_GLOBAL          (NULL + tk)
             162 LOAD_ATTR            (StringVar)
             172 PRECALL              0
             176 CALL                 0
             186 LOAD_FAST            (self)
             188 STORE_ATTR           (b_var)

175:         198 LOAD_GLOBAL          (NULL + ttk)
             210 LOAD_ATTR            (Label)
             220 LOAD_FAST            (self)
             222 LOAD_CONST           ("条件")
             224 KW_NAMES             (('text',))
             226 PRECALL              2
             230 CALL                 2
             240 LOAD_METHOD          (pack)
             262 LOAD_GLOBAL          (tk)
             274 LOAD_ATTR            (LEFT)
             284 KW_NAMES             (('side',))
             286 PRECALL              1
             290 CALL                 1
             300 POP_TOP

176:         302 LOAD_GLOBAL          (NULL + ttk)
             314 LOAD_ATTR            (Combobox)
             324 LOAD_FAST            (self)
             326 LOAD_FAST            (self)
             328 LOAD_ATTR            (a_var)
             338 LOAD_CONST           ("readonly")
             340 LOAD_CONST           (24)
             342 KW_NAMES             (('textvariable', 'state', 'width'))
             344 PRECALL              4
             348 CALL                 4
             358 LOAD_FAST            (self)
             360 STORE_ATTR           (a_combo)

177:         370 LOAD_FAST            (self)
             372 LOAD_ATTR            (a_combo)
             382 LOAD_METHOD          (pack)
             404 LOAD_GLOBAL          (tk)
             416 LOAD_ATTR            (LEFT)
             426 LOAD_CONST           (4)
             428 KW_NAMES             (('side', 'padx'))
             430 PRECALL              2
             434 CALL                 2
             444 POP_TOP

178:         446 LOAD_GLOBAL          (NULL + ttk)
             458 LOAD_ATTR            (Label)
             468 LOAD_FAST            (self)
             470 LOAD_CONST           ("＝")
             472 KW_NAMES             (('text',))
             474 PRECALL              2
             478 CALL                 2
             488 LOAD_METHOD          (pack)
             510 LOAD_GLOBAL          (tk)
             522 LOAD_ATTR            (LEFT)
             532 KW_NAMES             (('side',))
             534 PRECALL              1
             538 CALL                 1
             548 POP_TOP

179:         550 LOAD_GLOBAL          (NULL + ttk)
             562 LOAD_ATTR            (Combobox)
             572 LOAD_FAST            (self)
             574 LOAD_FAST            (self)
             576 LOAD_ATTR            (b_var)
             586 LOAD_CONST           ("readonly")
             588 LOAD_CONST           (24)
             590 KW_NAMES             (('textvariable', 'state', 'width'))
             592 PRECALL              4
             596 CALL                 4
             606 LOAD_FAST            (self)
             608 STORE_ATTR           (b_combo)

180:         618 LOAD_FAST            (self)
             620 LOAD_ATTR            (b_combo)
             630 LOAD_METHOD          (pack)
             652 LOAD_GLOBAL          (tk)
             664 LOAD_ATTR            (LEFT)
             674 LOAD_CONST           (4)
             676 KW_NAMES             (('side', 'padx'))
             678 PRECALL              2
             682 CALL                 2
             692 POP_TOP

181:         694 LOAD_GLOBAL          (NULL + ttk)
             706 LOAD_ATTR            (Button)
             716 LOAD_FAST            (self)
             718 LOAD_CONST           ("✕")
             720 LOAD_CONST           (3)
             722 LOAD_FAST            (on_remove)
             724 KW_NAMES             (('text', 'width', 'command'))
             726 PRECALL              4
             730 CALL                 4
             740 LOAD_METHOD          (pack)
             762 LOAD_GLOBAL          (tk)
             774 LOAD_ATTR            (LEFT)
             784 KW_NAMES             (('side',))
             786 PRECALL              1
             790 CALL                 1
             800 POP_TOP
             802 LOAD_CONST           (None)
             804 RETURN_VALUE


# Method Name:       refresh
# Filename:          app.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  1
# Stack size:        3
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        183
# Constants:
#    0: None
#    1: 'values'
# Names:
#    0: a_opts_getter
#    1: a_combo
#    2: b_opts_getter
#    3: b_combo
# Varnames:
#	self
# Positional arguments:
#	self

183:           0 RESUME               0

184:           2 LOAD_FAST            (self)
               4 LOAD_METHOD          (a_opts_getter)
              26 PRECALL              0
              30 CALL                 0
              40 LOAD_FAST            (self)
              42 LOAD_ATTR            (a_combo)
              52 LOAD_CONST           ("values")
              54 STORE_SUBSCR

185:          58 LOAD_FAST            (self)
              60 LOAD_METHOD          (b_opts_getter)
              82 PRECALL              0
              86 CALL                 0
              96 LOAD_FAST            (self)
              98 LOAD_ATTR            (b_combo)
             108 LOAD_CONST           ("values")
             110 STORE_SUBSCR
             114 LOAD_CONST           (None)
             116 RETURN_VALUE


# Method Name:       get_pair
# Filename:          app.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  1
# Stack size:        3
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        187
# Constants:
#    0: None
# Names:
#    0: a_var
#    1: get
#    2: b_var
# Varnames:
#	self
# Positional arguments:
#	self

187:           0 RESUME               0

188:           2 LOAD_FAST            (self)
               4 LOAD_ATTR            (a_var)
              14 LOAD_METHOD          (get)
              36 PRECALL              0
              40 CALL                 0
              50 LOAD_FAST            (self)
              52 LOAD_ATTR            (b_var)
              62 LOAD_METHOD          (get)
              84 PRECALL              0
              88 CALL                 0
              98 BUILD_TUPLE          2
             100 RETURN_VALUE


# Method Name:       __init__
# Filename:          app.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  1
# Stack size:        4
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        192
# Constants:
#    0: None
#    1: '1000x760'
#    2: 900
#    3: 680
#    4: '#eef2f7'
#    5: ('bg',)
#    6: ''
# Names:
#    0: DND_AVAILABLE
#    1: super
#    2: __init__
#    3: TkinterDnD
#    4: _require
#    5: title
#    6: APP_TITLE
#    7: geometry
#    8: minsize
#    9: configure
#   10: cond_rows
#   11: result_path
#   12: _build_style
#   13: _build_ui
# Varnames:
#	self
# Positional arguments:
#	self
# Free variables:
#    0: __class__
               0 COPY_FREE_VARS       1

192:           2 RESUME               0

193:           4 LOAD_GLOBAL          (DND_AVAILABLE)
              16 POP_JUMP_FORWARD_IF_FALSE (to 124)

194:          18 LOAD_GLOBAL          (NULL + super)
              30 PRECALL              0
              34 CALL                 0
              44 LOAD_METHOD          (__init__)
              66 PRECALL              0
              70 CALL                 0
              80 POP_TOP

195:          82 LOAD_GLOBAL          (NULL + TkinterDnD)
              94 LOAD_ATTR            (_require)
             104 LOAD_FAST            (self)
             106 PRECALL              1
             110 CALL                 1
             120 POP_TOP
             122 JUMP_FORWARD         (to 188)

197:     >>  124 LOAD_GLOBAL          (NULL + super)
             136 PRECALL              0
             140 CALL                 0
             150 LOAD_METHOD          (__init__)
             172 PRECALL              0
             176 CALL                 0
             186 POP_TOP

198:     >>  188 LOAD_FAST            (self)
             190 LOAD_METHOD          (title)
             212 LOAD_GLOBAL          (APP_TITLE)
             224 PRECALL              1
             228 CALL                 1
             238 POP_TOP

199:         240 LOAD_FAST            (self)
             242 LOAD_METHOD          (geometry)
             264 LOAD_CONST           ("1000x760")
             266 PRECALL              1
             270 CALL                 1
             280 POP_TOP

200:         282 LOAD_FAST            (self)
             284 LOAD_METHOD          (minsize)
             306 LOAD_CONST           (900)
             308 LOAD_CONST           (680)
             310 PRECALL              2
             314 CALL                 2
             324 POP_TOP

201:         326 LOAD_FAST            (self)
             328 LOAD_METHOD          (configure)
             350 LOAD_CONST           ("#eef2f7")
             352 KW_NAMES             (('bg',))
             354 PRECALL              1
             358 CALL                 1
             368 POP_TOP

203:         370 BUILD_LIST           0
             372 LOAD_FAST            (self)
             374 STORE_ATTR           (cond_rows)

204:         384 LOAD_CONST           ("")
             386 LOAD_FAST            (self)
             388 STORE_ATTR           (result_path)

205:         398 LOAD_FAST            (self)
             400 LOAD_METHOD          (_build_style)
             422 PRECALL              0
             426 CALL                 0
             436 POP_TOP

206:         438 LOAD_FAST            (self)
             440 LOAD_METHOD          (_build_ui)
             462 PRECALL              0
             466 CALL                 0
             476 POP_TOP
             478 LOAD_CONST           (None)
             480 RETURN_VALUE


# Method Name:       _build_style
# Filename:          app.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  2
# Stack size:        5
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        208
# Constants:
#    0: None
#    1: 'clam'
#    2: 'Title.TLabel'
#    3: ('Microsoft YaHei UI', 16, 'bold')
#    4: '#1a3a5c'
#    5: ('font', 'foreground')
#    6: 'Sub.TLabel'
#    7: ('Microsoft YaHei UI', 9)
#    8: '#6b7c93'
#    9: 'Head.TLabelframe.Label'
#   10: ('Microsoft YaHei UI', 10, 'bold')
#   11: ('font',)
#   12: 'Accent.TButton'
# Names:
#    0: ttk
#    1: Style
#    2: theme_use
#    3: Exception
#    4: configure
# Varnames:
#	self, st
# Positional arguments:
#	self
# Local variables:
#    1: st

208:           0 RESUME               0

209:           2 LOAD_GLOBAL          (NULL + ttk)
              14 LOAD_ATTR            (Style)
              24 LOAD_FAST            (self)
              26 PRECALL              1
              30 CALL                 1
              40 STORE_FAST           (st)

210:          42 NOP

211:          44 LOAD_FAST            (st)
              46 LOAD_METHOD          (theme_use)
              68 LOAD_CONST           ("clam")
              70 PRECALL              1
              74 CALL                 1
              84 POP_TOP
              86 JUMP_FORWARD         (to 120)
              88 PUSH_EXC_INFO

212:          90 LOAD_GLOBAL          (Exception)
             102 CHECK_EXC_MATCH
             104 POP_JUMP_FORWARD_IF_FALSE (to 112)
             106 POP_TOP

213:         108 POP_EXCEPT
             110 JUMP_FORWARD         (to 120)

212:     >>  112 RERAISE              0
             114 COPY                 3
             116 POP_EXCEPT
             118 RERAISE              1

214:     >>  120 LOAD_FAST            (st)
             122 LOAD_METHOD          (configure)
             144 LOAD_CONST           ("Title.TLabel")
             146 LOAD_CONST           (('Microsoft YaHei UI', 16, 'bold'))
             148 LOAD_CONST           ("#1a3a5c")
             150 KW_NAMES             (('font', 'foreground'))
             152 PRECALL              3
             156 CALL                 3
             166 POP_TOP

215:         168 LOAD_FAST            (st)
             170 LOAD_METHOD          (configure)
             192 LOAD_CONST           ("Sub.TLabel")
             194 LOAD_CONST           (('Microsoft YaHei UI', 9))
             196 LOAD_CONST           ("#6b7c93")
             198 KW_NAMES             (('font', 'foreground'))
             200 PRECALL              3
             204 CALL                 3
             214 POP_TOP

216:         216 LOAD_FAST            (st)
             218 LOAD_METHOD          (configure)
             240 LOAD_CONST           ("Head.TLabelframe.Label")
             242 LOAD_CONST           (('Microsoft YaHei UI', 10, 'bold'))
             244 KW_NAMES             (('font',))
             246 PRECALL              2
             250 CALL                 2
             260 POP_TOP

217:         262 LOAD_FAST            (st)
             264 LOAD_METHOD          (configure)
             286 LOAD_CONST           ("Accent.TButton")
             288 LOAD_CONST           (('Microsoft YaHei UI', 10, 'bold'))
             290 KW_NAMES             (('font',))
             292 PRECALL              2
             296 CALL                 2
             306 POP_TOP
             308 LOAD_CONST           (None)
             310 RETURN_VALUE

ExceptionTable:
  44 to 84 -> 88 [0]
  88 to 106 -> 114 [1] lasti
  112 to 112 -> 114 [1] lasti

# Method Name:       _build_ui
# Filename:          app.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  15
# Stack size:        8
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        219
# Constants:
#    0: None
#    1: (16, 12, 16, 4)
#    2: ('padding',)
#    3: ('fill',)
#    4: 'Excel 多条件匹配工具'
#    5: 'Title.TLabel'
#    6: ('text', 'style')
#    7: ('side',)
#    8: '  按 N 组条件把「数据源表」的列匹配到「目标表」，生成新文件'
#    9: 'Sub.TLabel'
#   10: (8, 0)
#   11: ('side', 'pady')
#   12: (16, 8, 16, 0)
#   13: 0
#   14: 1
#   15: ('weight',)
#   16: '① 目标表（要写入结果的表，如 888）'
#   17: '目标表'
#   18: '② 数据源表（提供数据的表，如 999）'
#   19: '数据源表'
#   20: 'nsew'
#   21: (0, 8)
#   22: ('row', 'column', 'sticky', 'padx')
#   23: '③ 匹配条件（可多组，必须同时满足）'
#   24: 10
#   25: ('text', 'padding')
#   26: 16
#   27: ('fill', 'padx', 'pady')
#   28: '左边选目标表的列，右边选数据源表的列；两列内容相等才算匹配。'
#   29: (0, 6)
#   30: ('anchor', 'pady')
#   31: (6, 0)
#   32: ('fill', 'pady')
#   33: '＋ 添加条件'
#   34: ('text', 'command')
#   35: '－ 移除最后条件'
#   36: 6
#   37: ('side', 'padx')
#   38: '（先载入两个表格再选列）'
#   39: 8
#   40: '④ 取值与写入'
#   41: 4
#   42: 3
#   43: '从数据源表取哪一列的值：'
#   44: 26
#   45: ('text', 'width', 'anchor')
#   46: 'readonly'
#   47: 40
#   48: ('textvariable', 'state', 'width')
#   49: '（要匹配过来的数据）'
#   50: '写入目标表的哪一列：'
#   51: 'normal'
#   52: '（可直接输入列字母，如 C）'
#   53: '另存位置（不勾选“写入原表”时生效）：'
#   54: 30
#   55: ('textvariable',)
#   56: True
#   57: ('side', 'fill', 'expand')
#   58: '浏览…'
#   59: ('text', 'command', 'width')
#   60: '⑤ 选项'
#   61: False
#   62: ('value',)
#   63: 2
#   64: '忽略大小写/首尾空格（推荐）'
#   65: ('text', 'variable')
#   66: '覆盖目标列已有内容'
#   67: '写入原表（勾选=直接改原文件；不勾选=另存）'
#   68: ('text', 'variable', 'command')
#   69: (16, 10)
#   70: '预览匹配结果'
#   71: '▶ 开始匹配并生成文件'
#   72: 'Accent.TButton'
#   73: ('text', 'style', 'command')
#   74: '就绪'
#   75: ('textvariable', 'style')
#   76: '结果 / 日志'
#   77: (4, 16)
#   78: ('fill', 'expand', 'padx', 'pady')
#   79: ('Consolas', 10)
#   80: '#fbfcfe'
#   81: '#26374a'
#   82: ('height', 'font', 'bg', 'fg', 'wrap')
#   83: ('fill', 'expand', 'side')
#   84: ('command',)
#   85: ('side', 'fill')
#   86: ('yscrollcommand',)
# Names:
#    0: ttk
#    1: Frame
#    2: pack
#    3: tk
#    4: X
#    5: Label
#    6: LEFT
#    7: columnconfigure
#    8: TablePanel
#    9: _on_file_loaded
#   10: target_panel
#   11: source_panel
#   12: grid
#   13: LabelFrame
#   14: W
#   15: cond_container
#   16: Button
#   17: add_condition
#   18: remove_last_condition
#   19: cond_hint_lbl
#   20: StringVar
#   21: value_var
#   22: target_col_var
#   23: Combobox
#   24: value_combo
#   25: target_col_combo
#   26: save_path_var
#   27: Entry
#   28: save_entry
#   29: _browse_save
#   30: BooleanVar
#   31: overwrite_var
#   32: ignorecase_var
#   33: write_original_var
#   34: Checkbutton
#   35: _on_write_mode_change
#   36: on_preview
#   37: preview_btn
#   38: on_run
#   39: run_btn
#   40: status_var
#   41: RIGHT
#   42: BOTH
#   43: Text
#   44: NONE
#   45: log
#   46: Scrollbar
#   47: yview
#   48: Y
#   49: config
#   50: set
# Varnames:
#	self, head, tables, cond_frame, hint, btn_row, io, r1, r2, r3, opt, o1, act, logf, sb
# Positional arguments:
#	self
# Local variables:
#    1: head
#    2: tables
#    3: cond_frame
#    4: hint
#    5: btn_row
#    6: io
#    7: r1
#    8: r2
#    9: r3
#   10: opt
#   11: o1
#   12: act
#   13: logf
#   14: sb

219:           0 RESUME               0

221:           2 LOAD_GLOBAL          (NULL + ttk)
              14 LOAD_ATTR            (Frame)
              24 LOAD_FAST            (self)
              26 LOAD_CONST           ((16, 12, 16, 4))
              28 KW_NAMES             (('padding',))
              30 PRECALL              2
              34 CALL                 2
              44 STORE_FAST           (head)

222:          46 LOAD_FAST            (head)
              48 LOAD_METHOD          (pack)
              70 LOAD_GLOBAL          (tk)
              82 LOAD_ATTR            (X)
              92 KW_NAMES             (('fill',))
              94 PRECALL              1
              98 CALL                 1
             108 POP_TOP

223:         110 LOAD_GLOBAL          (NULL + ttk)
             122 LOAD_ATTR            (Label)
             132 LOAD_FAST            (head)
             134 LOAD_CONST           ("Excel 多条件匹配工具")
             136 LOAD_CONST           ("Title.TLabel")
             138 KW_NAMES             (('text', 'style'))
             140 PRECALL              3
             144 CALL                 3
             154 LOAD_METHOD          (pack)
             176 LOAD_GLOBAL          (tk)
             188 LOAD_ATTR            (LEFT)
             198 KW_NAMES             (('side',))
             200 PRECALL              1
             204 CALL                 1
             214 POP_TOP

224:         216 LOAD_GLOBAL          (NULL + ttk)
             228 LOAD_ATTR            (Label)
             238 LOAD_FAST            (head)
             240 LOAD_CONST           ("  按 N 组条件把「数据源表」的列匹配到「目标表」，生成新文件")

225:         242 LOAD_CONST           ("Sub.TLabel")

224:         244 KW_NAMES             (('text', 'style'))
             246 PRECALL              3
             250 CALL                 3

225:         260 LOAD_METHOD          (pack)
             282 LOAD_GLOBAL          (tk)
             294 LOAD_ATTR            (LEFT)
             304 LOAD_CONST           ((8, 0))
             306 KW_NAMES             (('side', 'pady'))
             308 PRECALL              2
             312 CALL                 2
             322 POP_TOP

228:         324 LOAD_GLOBAL          (NULL + ttk)
             336 LOAD_ATTR            (Frame)
             346 LOAD_FAST            (self)
             348 LOAD_CONST           ((16, 8, 16, 0))
             350 KW_NAMES             (('padding',))
             352 PRECALL              2
             356 CALL                 2
             366 STORE_FAST           (tables)

229:         368 LOAD_FAST            (tables)
             370 LOAD_METHOD          (pack)
             392 LOAD_GLOBAL          (tk)
             404 LOAD_ATTR            (X)
             414 KW_NAMES             (('fill',))
             416 PRECALL              1
             420 CALL                 1
             430 POP_TOP

230:         432 LOAD_FAST            (tables)
             434 LOAD_METHOD          (columnconfigure)
             456 LOAD_CONST           (0)
             458 LOAD_CONST           (1)
             460 KW_NAMES             (('weight',))
             462 PRECALL              2
             466 CALL                 2
             476 POP_TOP

231:         478 LOAD_FAST            (tables)
             480 LOAD_METHOD          (columnconfigure)
             502 LOAD_CONST           (1)
             504 LOAD_CONST           (1)
             506 KW_NAMES             (('weight',))
             508 PRECALL              2
             512 CALL                 2
             522 POP_TOP

233:         524 LOAD_GLOBAL          (NULL + TablePanel)
             536 LOAD_FAST            (tables)
             538 LOAD_CONST           ("① 目标表（要写入结果的表，如 888）")
             540 LOAD_CONST           ("目标表")
             542 LOAD_FAST            (self)
             544 LOAD_ATTR            (_on_file_loaded)
             554 PRECALL              4
             558 CALL                 4
             568 LOAD_FAST            (self)
             570 STORE_ATTR           (target_panel)

234:         580 LOAD_GLOBAL          (NULL + TablePanel)
             592 LOAD_FAST            (tables)
             594 LOAD_CONST           ("② 数据源表（提供数据的表，如 999）")
             596 LOAD_CONST           ("数据源表")
             598 LOAD_FAST            (self)
             600 LOAD_ATTR            (_on_file_loaded)
             610 PRECALL              4
             614 CALL                 4
             624 LOAD_FAST            (self)
             626 STORE_ATTR           (source_panel)

235:         636 LOAD_FAST            (self)
             638 LOAD_ATTR            (target_panel)
             648 LOAD_METHOD          (grid)
             670 LOAD_CONST           (0)
             672 LOAD_CONST           (0)
             674 LOAD_CONST           ("nsew")
             676 LOAD_CONST           ((0, 8))
             678 KW_NAMES             (('row', 'column', 'sticky', 'padx'))
             680 PRECALL              4
             684 CALL                 4
             694 POP_TOP

236:         696 LOAD_FAST            (self)
             698 LOAD_ATTR            (source_panel)
             708 LOAD_METHOD          (grid)
             730 LOAD_CONST           (0)
             732 LOAD_CONST           (1)
             734 LOAD_CONST           ("nsew")
             736 LOAD_CONST           ((8, 0))
             738 KW_NAMES             (('row', 'column', 'sticky', 'padx'))
             740 PRECALL              4
             744 CALL                 4
             754 POP_TOP

239:         756 LOAD_GLOBAL          (NULL + ttk)
             768 LOAD_ATTR            (LabelFrame)
             778 LOAD_FAST            (self)
             780 LOAD_CONST           ("③ 匹配条件（可多组，必须同时满足）")
             782 LOAD_CONST           (10)
             784 KW_NAMES             (('text', 'padding'))
             786 PRECALL              3
             790 CALL                 3
             800 STORE_FAST           (cond_frame)

240:         802 LOAD_FAST            (cond_frame)
             804 LOAD_METHOD          (pack)
             826 LOAD_GLOBAL          (tk)
             838 LOAD_ATTR            (X)
             848 LOAD_CONST           (16)
             850 LOAD_CONST           (10)
             852 KW_NAMES             (('fill', 'padx', 'pady'))
             854 PRECALL              3
             858 CALL                 3
             868 POP_TOP

241:         870 LOAD_GLOBAL          (NULL + ttk)
             882 LOAD_ATTR            (Label)
             892 LOAD_FAST            (cond_frame)
             894 LOAD_CONST           ("左边选目标表的列，右边选数据源表的列；两列内容相等才算匹配。")

242:         896 LOAD_CONST           ("Sub.TLabel")

241:         898 KW_NAMES             (('text', 'style'))
             900 PRECALL              3
             904 CALL                 3
             914 STORE_FAST           (hint)

243:         916 LOAD_FAST            (hint)
             918 LOAD_METHOD          (pack)
             940 LOAD_GLOBAL          (tk)
             952 LOAD_ATTR            (W)
             962 LOAD_CONST           ((0, 6))
             964 KW_NAMES             (('anchor', 'pady'))
             966 PRECALL              2
             970 CALL                 2
             980 POP_TOP

244:         982 LOAD_GLOBAL          (NULL + ttk)
             994 LOAD_ATTR            (Frame)
            1004 LOAD_FAST            (cond_frame)
            1006 PRECALL              1
            1010 CALL                 1
            1020 LOAD_FAST            (self)
            1022 STORE_ATTR           (cond_container)

245:        1032 LOAD_FAST            (self)
            1034 LOAD_ATTR            (cond_container)
            1044 LOAD_METHOD          (pack)
            1066 LOAD_GLOBAL          (tk)
            1078 LOAD_ATTR            (X)
            1088 KW_NAMES             (('fill',))
            1090 PRECALL              1
            1094 CALL                 1
            1104 POP_TOP

246:        1106 LOAD_GLOBAL          (NULL + ttk)
            1118 LOAD_ATTR            (Frame)
            1128 LOAD_FAST            (cond_frame)
            1130 PRECALL              1
            1134 CALL                 1
            1144 STORE_FAST           (btn_row)

247:        1146 LOAD_FAST            (btn_row)
            1148 LOAD_METHOD          (pack)
            1170 LOAD_GLOBAL          (tk)
            1182 LOAD_ATTR            (X)
            1192 LOAD_CONST           ((6, 0))
            1194 KW_NAMES             (('fill', 'pady'))
            1196 PRECALL              2
            1200 CALL                 2
            1210 POP_TOP

248:        1212 LOAD_GLOBAL          (NULL + ttk)
            1224 LOAD_ATTR            (Button)
            1234 LOAD_FAST            (btn_row)
            1236 LOAD_CONST           ("＋ 添加条件")
            1238 LOAD_FAST            (self)
            1240 LOAD_ATTR            (add_condition)
            1250 KW_NAMES             (('text', 'command'))
            1252 PRECALL              3
            1256 CALL                 3
            1266 LOAD_METHOD          (pack)
            1288 LOAD_GLOBAL          (tk)
            1300 LOAD_ATTR            (LEFT)
            1310 KW_NAMES             (('side',))
            1312 PRECALL              1
            1316 CALL                 1
            1326 POP_TOP

249:        1328 LOAD_GLOBAL          (NULL + ttk)
            1340 LOAD_ATTR            (Button)
            1350 LOAD_FAST            (btn_row)
            1352 LOAD_CONST           ("－ 移除最后条件")
            1354 LOAD_FAST            (self)
            1356 LOAD_ATTR            (remove_last_condition)
            1366 KW_NAMES             (('text', 'command'))
            1368 PRECALL              3
            1372 CALL                 3
            1382 LOAD_METHOD          (pack)
            1404 LOAD_GLOBAL          (tk)
            1416 LOAD_ATTR            (LEFT)
            1426 LOAD_CONST           (6)
            1428 KW_NAMES             (('side', 'padx'))
            1430 PRECALL              2
            1434 CALL                 2
            1444 POP_TOP

250:        1446 LOAD_GLOBAL          (NULL + ttk)
            1458 LOAD_ATTR            (Label)
            1468 LOAD_FAST            (btn_row)
            1470 LOAD_CONST           ("（先载入两个表格再选列）")
            1472 LOAD_CONST           ("Sub.TLabel")
            1474 KW_NAMES             (('text', 'style'))
            1476 PRECALL              3
            1480 CALL                 3
            1490 LOAD_FAST            (self)
            1492 STORE_ATTR           (cond_hint_lbl)

251:        1502 LOAD_FAST            (self)
            1504 LOAD_ATTR            (cond_hint_lbl)
            1514 LOAD_METHOD          (pack)
            1536 LOAD_GLOBAL          (tk)
            1548 LOAD_ATTR            (LEFT)
            1558 LOAD_CONST           (8)
            1560 KW_NAMES             (('side', 'padx'))
            1562 PRECALL              2
            1566 CALL                 2
            1576 POP_TOP

254:        1578 LOAD_GLOBAL          (NULL + ttk)
            1590 LOAD_ATTR            (LabelFrame)
            1600 LOAD_FAST            (self)
            1602 LOAD_CONST           ("④ 取值与写入")
            1604 LOAD_CONST           (10)
            1606 KW_NAMES             (('text', 'padding'))
            1608 PRECALL              3
            1612 CALL                 3
            1622 STORE_FAST           (io)

255:        1624 LOAD_FAST            (io)
            1626 LOAD_METHOD          (pack)
            1648 LOAD_GLOBAL          (tk)
            1660 LOAD_ATTR            (X)
            1670 LOAD_CONST           (16)
            1672 LOAD_CONST           (4)
            1674 KW_NAMES             (('fill', 'padx', 'pady'))
            1676 PRECALL              3
            1680 CALL                 3
            1690 POP_TOP

256:        1692 LOAD_GLOBAL          (NULL + tk)
            1704 LOAD_ATTR            (StringVar)
            1714 PRECALL              0
            1718 CALL                 0
            1728 LOAD_FAST            (self)
            1730 STORE_ATTR           (value_var)

257:        1740 LOAD_GLOBAL          (NULL + tk)
            1752 LOAD_ATTR            (StringVar)
            1762 PRECALL              0
            1766 CALL                 0
            1776 LOAD_FAST            (self)
            1778 STORE_ATTR           (target_col_var)

258:        1788 LOAD_GLOBAL          (NULL + ttk)
            1800 LOAD_ATTR            (Frame)
            1810 LOAD_FAST            (io)
            1812 PRECALL              1
            1816 CALL                 1
            1826 STORE_FAST           (r1)
            1828 LOAD_FAST            (r1)
            1830 LOAD_METHOD          (pack)
            1852 LOAD_GLOBAL          (tk)
            1864 LOAD_ATTR            (X)
            1874 LOAD_CONST           (3)
            1876 KW_NAMES             (('fill', 'pady'))
            1878 PRECALL              2
            1882 CALL                 2
            1892 POP_TOP

259:        1894 LOAD_GLOBAL          (NULL + ttk)
            1906 LOAD_ATTR            (Label)
            1916 LOAD_FAST            (r1)
            1918 LOAD_CONST           ("从数据源表取哪一列的值：")
            1920 LOAD_CONST           (26)
            1922 LOAD_GLOBAL          (tk)
            1934 LOAD_ATTR            (W)
            1944 KW_NAMES             (('text', 'width', 'anchor'))
            1946 PRECALL              4
            1950 CALL                 4
            1960 LOAD_METHOD          (pack)
            1982 LOAD_GLOBAL          (tk)
            1994 LOAD_ATTR            (LEFT)
            2004 KW_NAMES             (('side',))
            2006 PRECALL              1
            2010 CALL                 1
            2020 POP_TOP

260:        2022 LOAD_GLOBAL          (NULL + ttk)
            2034 LOAD_ATTR            (Combobox)
            2044 LOAD_FAST            (r1)
            2046 LOAD_FAST            (self)
            2048 LOAD_ATTR            (value_var)
            2058 LOAD_CONST           ("readonly")
            2060 LOAD_CONST           (40)
            2062 KW_NAMES             (('textvariable', 'state', 'width'))
            2064 PRECALL              4
            2068 CALL                 4
            2078 LOAD_FAST            (self)
            2080 STORE_ATTR           (value_combo)

261:        2090 LOAD_FAST            (self)
            2092 LOAD_ATTR            (value_combo)
            2102 LOAD_METHOD          (pack)
            2124 LOAD_GLOBAL          (tk)
            2136 LOAD_ATTR            (LEFT)
            2146 KW_NAMES             (('side',))
            2148 PRECALL              1
            2152 CALL                 1
            2162 POP_TOP

262:        2164 LOAD_GLOBAL          (NULL + ttk)
            2176 LOAD_ATTR            (Label)
            2186 LOAD_FAST            (r1)
            2188 LOAD_CONST           ("（要匹配过来的数据）")
            2190 LOAD_CONST           ("Sub.TLabel")
            2192 KW_NAMES             (('text', 'style'))
            2194 PRECALL              3
            2198 CALL                 3
            2208 LOAD_METHOD          (pack)
            2230 LOAD_GLOBAL          (tk)
            2242 LOAD_ATTR            (LEFT)
            2252 LOAD_CONST           (6)
            2254 KW_NAMES             (('side', 'padx'))
            2256 PRECALL              2
            2260 CALL                 2
            2270 POP_TOP

263:        2272 LOAD_GLOBAL          (NULL + ttk)
            2284 LOAD_ATTR            (Frame)
            2294 LOAD_FAST            (io)
            2296 PRECALL              1
            2300 CALL                 1
            2310 STORE_FAST           (r2)
            2312 LOAD_FAST            (r2)
            2314 LOAD_METHOD          (pack)
            2336 LOAD_GLOBAL          (tk)
            2348 LOAD_ATTR            (X)
            2358 LOAD_CONST           (3)
            2360 KW_NAMES             (('fill', 'pady'))
            2362 PRECALL              2
            2366 CALL                 2
            2376 POP_TOP

264:        2378 LOAD_GLOBAL          (NULL + ttk)
            2390 LOAD_ATTR            (Label)
            2400 LOAD_FAST            (r2)
            2402 LOAD_CONST           ("写入目标表的哪一列：")
            2404 LOAD_CONST           (26)
            2406 LOAD_GLOBAL          (tk)
            2418 LOAD_ATTR            (W)
            2428 KW_NAMES             (('text', 'width', 'anchor'))
            2430 PRECALL              4
            2434 CALL                 4
            2444 LOAD_METHOD          (pack)
            2466 LOAD_GLOBAL          (tk)
            2478 LOAD_ATTR            (LEFT)
            2488 KW_NAMES             (('side',))
            2490 PRECALL              1
            2494 CALL                 1
            2504 POP_TOP

265:        2506 LOAD_GLOBAL          (NULL + ttk)
            2518 LOAD_ATTR            (Combobox)
            2528 LOAD_FAST            (r2)
            2530 LOAD_FAST            (self)
            2532 LOAD_ATTR            (target_col_var)
            2542 LOAD_CONST           ("normal")
            2544 LOAD_CONST           (40)
            2546 KW_NAMES             (('textvariable', 'state', 'width'))
            2548 PRECALL              4
            2552 CALL                 4
            2562 LOAD_FAST            (self)
            2564 STORE_ATTR           (target_col_combo)

266:        2574 LOAD_FAST            (self)
            2576 LOAD_ATTR            (target_col_combo)
            2586 LOAD_METHOD          (pack)
            2608 LOAD_GLOBAL          (tk)
            2620 LOAD_ATTR            (LEFT)
            2630 KW_NAMES             (('side',))
            2632 PRECALL              1
            2636 CALL                 1
            2646 POP_TOP

267:        2648 LOAD_GLOBAL          (NULL + ttk)
            2660 LOAD_ATTR            (Label)
            2670 LOAD_FAST            (r2)
            2672 LOAD_CONST           ("（可直接输入列字母，如 C）")
            2674 LOAD_CONST           ("Sub.TLabel")
            2676 KW_NAMES             (('text', 'style'))
            2678 PRECALL              3
            2682 CALL                 3
            2692 LOAD_METHOD          (pack)
            2714 LOAD_GLOBAL          (tk)
            2726 LOAD_ATTR            (LEFT)
            2736 LOAD_CONST           (6)
            2738 KW_NAMES             (('side', 'padx'))
            2740 PRECALL              2
            2744 CALL                 2
            2754 POP_TOP

268:        2756 LOAD_GLOBAL          (NULL + ttk)
            2768 LOAD_ATTR            (Frame)
            2778 LOAD_FAST            (io)
            2780 PRECALL              1
            2784 CALL                 1
            2794 STORE_FAST           (r3)
            2796 LOAD_FAST            (r3)
            2798 LOAD_METHOD          (pack)
            2820 LOAD_GLOBAL          (tk)
            2832 LOAD_ATTR            (X)
            2842 LOAD_CONST           (3)
            2844 KW_NAMES             (('fill', 'pady'))
            2846 PRECALL              2
            2850 CALL                 2
            2860 POP_TOP

269:        2862 LOAD_GLOBAL          (NULL + ttk)
            2874 LOAD_ATTR            (Label)
            2884 LOAD_FAST            (r3)
            2886 LOAD_CONST           ("另存位置（不勾选“写入原表”时生效）：")
            2888 LOAD_CONST           (30)
            2890 LOAD_GLOBAL          (tk)
            2902 LOAD_ATTR            (W)
            2912 KW_NAMES             (('text', 'width', 'anchor'))
            2914 PRECALL              4
            2918 CALL                 4
            2928 LOAD_METHOD          (pack)
            2950 LOAD_GLOBAL          (tk)
            2962 LOAD_ATTR            (LEFT)
            2972 KW_NAMES             (('side',))
            2974 PRECALL              1
            2978 CALL                 1
            2988 POP_TOP

270:        2990 LOAD_GLOBAL          (NULL + tk)
            3002 LOAD_ATTR            (StringVar)
            3012 PRECALL              0
            3016 CALL                 0
            3026 LOAD_FAST            (self)
            3028 STORE_ATTR           (save_path_var)

271:        3038 LOAD_GLOBAL          (NULL + ttk)
            3050 LOAD_ATTR            (Entry)
            3060 LOAD_FAST            (r3)
            3062 LOAD_FAST            (self)
            3064 LOAD_ATTR            (save_path_var)
            3074 KW_NAMES             (('textvariable',))
            3076 PRECALL              2
            3080 CALL                 2
            3090 LOAD_FAST            (self)
            3092 STORE_ATTR           (save_entry)

272:        3102 LOAD_FAST            (self)
            3104 LOAD_ATTR            (save_entry)
            3114 LOAD_METHOD          (pack)
            3136 LOAD_GLOBAL          (tk)
            3148 LOAD_ATTR            (LEFT)
            3158 LOAD_GLOBAL          (tk)
            3170 LOAD_ATTR            (X)
            3180 LOAD_CONST           (True)
            3182 KW_NAMES             (('side', 'fill', 'expand'))
            3184 PRECALL              3
            3188 CALL                 3
            3198 POP_TOP

273:        3200 LOAD_GLOBAL          (NULL + ttk)
            3212 LOAD_ATTR            (Button)
            3222 LOAD_FAST            (r3)
            3224 LOAD_CONST           ("浏览…")
            3226 LOAD_FAST            (self)
            3228 LOAD_ATTR            (_browse_save)
            3238 LOAD_CONST           (8)
            3240 KW_NAMES             (('text', 'command', 'width'))
            3242 PRECALL              4
            3246 CALL                 4
            3256 LOAD_METHOD          (pack)
            3278 LOAD_GLOBAL          (tk)
            3290 LOAD_ATTR            (LEFT)
            3300 LOAD_CONST           ((6, 0))
            3302 KW_NAMES             (('side', 'padx'))
            3304 PRECALL              2
            3308 CALL                 2
            3318 POP_TOP

276:        3320 LOAD_GLOBAL          (NULL + ttk)
            3332 LOAD_ATTR            (LabelFrame)
            3342 LOAD_FAST            (self)
            3344 LOAD_CONST           ("⑤ 选项")
            3346 LOAD_CONST           (10)
            3348 KW_NAMES             (('text', 'padding'))
            3350 PRECALL              3
            3354 CALL                 3
            3364 STORE_FAST           (opt)

277:        3366 LOAD_FAST            (opt)
            3368 LOAD_METHOD          (pack)
            3390 LOAD_GLOBAL          (tk)
            3402 LOAD_ATTR            (X)
            3412 LOAD_CONST           (16)
            3414 LOAD_CONST           (4)
            3416 KW_NAMES             (('fill', 'padx', 'pady'))
            3418 PRECALL              3
            3422 CALL                 3
            3432 POP_TOP

278:        3434 LOAD_GLOBAL          (NULL + tk)
            3446 LOAD_ATTR            (BooleanVar)
            3456 LOAD_CONST           (False)
            3458 KW_NAMES             (('value',))
            3460 PRECALL              1
            3464 CALL                 1
            3474 LOAD_FAST            (self)
            3476 STORE_ATTR           (overwrite_var)

279:        3486 LOAD_GLOBAL          (NULL + tk)
            3498 LOAD_ATTR            (BooleanVar)
            3508 LOAD_CONST           (True)
            3510 KW_NAMES             (('value',))
            3512 PRECALL              1
            3516 CALL                 1
            3526 LOAD_FAST            (self)
            3528 STORE_ATTR           (ignorecase_var)

280:        3538 LOAD_GLOBAL          (NULL + tk)
            3550 LOAD_ATTR            (BooleanVar)
            3560 LOAD_CONST           (False)
            3562 KW_NAMES             (('value',))
            3564 PRECALL              1
            3568 CALL                 1
            3578 LOAD_FAST            (self)
            3580 STORE_ATTR           (write_original_var)

281:        3590 LOAD_GLOBAL          (NULL + ttk)
            3602 LOAD_ATTR            (Frame)
            3612 LOAD_FAST            (opt)
            3614 PRECALL              1
            3618 CALL                 1
            3628 STORE_FAST           (o1)
            3630 LOAD_FAST            (o1)
            3632 LOAD_METHOD          (pack)
            3654 LOAD_GLOBAL          (tk)
            3666 LOAD_ATTR            (X)
            3676 LOAD_CONST           (2)
            3678 KW_NAMES             (('fill', 'pady'))
            3680 PRECALL              2
            3684 CALL                 2
            3694 POP_TOP

282:        3696 LOAD_GLOBAL          (NULL + ttk)
            3708 LOAD_ATTR            (Checkbutton)
            3718 LOAD_FAST            (o1)
            3720 LOAD_CONST           ("忽略大小写/首尾空格（推荐）")
            3722 LOAD_FAST            (self)
            3724 LOAD_ATTR            (ignorecase_var)
            3734 KW_NAMES             (('text', 'variable'))
            3736 PRECALL              3
            3740 CALL                 3
            3750 LOAD_METHOD          (pack)
            3772 LOAD_GLOBAL          (tk)
            3784 LOAD_ATTR            (LEFT)
            3794 KW_NAMES             (('side',))
            3796 PRECALL              1
            3800 CALL                 1
            3810 POP_TOP

283:        3812 LOAD_GLOBAL          (NULL + ttk)
            3824 LOAD_ATTR            (Checkbutton)
            3834 LOAD_FAST            (o1)
            3836 LOAD_CONST           ("覆盖目标列已有内容")
            3838 LOAD_FAST            (self)
            3840 LOAD_ATTR            (overwrite_var)
            3850 KW_NAMES             (('text', 'variable'))
            3852 PRECALL              3
            3856 CALL                 3
            3866 LOAD_METHOD          (pack)
            3888 LOAD_GLOBAL          (tk)
            3900 LOAD_ATTR            (LEFT)
            3910 LOAD_CONST           (16)
            3912 KW_NAMES             (('side', 'padx'))
            3914 PRECALL              2
            3918 CALL                 2
            3928 POP_TOP

284:        3930 LOAD_GLOBAL          (NULL + ttk)
            3942 LOAD_ATTR            (Checkbutton)
            3952 LOAD_FAST            (o1)
            3954 LOAD_CONST           ("写入原表（勾选=直接改原文件；不勾选=另存）")

285:        3956 LOAD_FAST            (self)
            3958 LOAD_ATTR            (write_original_var)
            3968 LOAD_FAST            (self)
            3970 LOAD_ATTR            (_on_write_mode_change)

284:        3980 KW_NAMES             (('text', 'variable', 'command'))
            3982 PRECALL              4
            3986 CALL                 4

285:        3996 LOAD_METHOD          (pack)
            4018 LOAD_GLOBAL          (tk)
            4030 LOAD_ATTR            (LEFT)
            4040 LOAD_CONST           (16)
            4042 KW_NAMES             (('side', 'padx'))
            4044 PRECALL              2
            4048 CALL                 2
            4058 POP_TOP

287:        4060 LOAD_GLOBAL          (NULL + ttk)
            4072 LOAD_ATTR            (Frame)
            4082 LOAD_FAST            (self)
            4084 LOAD_CONST           ((16, 10))
            4086 KW_NAMES             (('padding',))
            4088 PRECALL              2
            4092 CALL                 2
            4102 STORE_FAST           (act)

288:        4104 LOAD_FAST            (act)
            4106 LOAD_METHOD          (pack)
            4128 LOAD_GLOBAL          (tk)
            4140 LOAD_ATTR            (X)
            4150 KW_NAMES             (('fill',))
            4152 PRECALL              1
            4156 CALL                 1
            4166 POP_TOP

289:        4168 LOAD_GLOBAL          (NULL + ttk)
            4180 LOAD_ATTR            (Button)
            4190 LOAD_FAST            (act)
            4192 LOAD_CONST           ("预览匹配结果")
            4194 LOAD_FAST            (self)
            4196 LOAD_ATTR            (on_preview)
            4206 KW_NAMES             (('text', 'command'))
            4208 PRECALL              3
            4212 CALL                 3
            4222 LOAD_FAST            (self)
            4224 STORE_ATTR           (preview_btn)

290:        4234 LOAD_FAST            (self)
            4236 LOAD_ATTR            (preview_btn)
            4246 LOAD_METHOD          (pack)
            4268 LOAD_GLOBAL          (tk)
            4280 LOAD_ATTR            (LEFT)
            4290 LOAD_CONST           ((0, 8))
            4292 KW_NAMES             (('side', 'padx'))
            4294 PRECALL              2
            4298 CALL                 2
            4308 POP_TOP

291:        4310 LOAD_GLOBAL          (NULL + ttk)
            4322 LOAD_ATTR            (Button)
            4332 LOAD_FAST            (act)
            4334 LOAD_CONST           ("▶ 开始匹配并生成文件")
            4336 LOAD_CONST           ("Accent.TButton")
            4338 LOAD_FAST            (self)
            4340 LOAD_ATTR            (on_run)
            4350 KW_NAMES             (('text', 'style', 'command'))
            4352 PRECALL              4
            4356 CALL                 4
            4366 LOAD_FAST            (self)
            4368 STORE_ATTR           (run_btn)

292:        4378 LOAD_FAST            (self)
            4380 LOAD_ATTR            (run_btn)
            4390 LOAD_METHOD          (pack)
            4412 LOAD_GLOBAL          (tk)
            4424 LOAD_ATTR            (LEFT)
            4434 KW_NAMES             (('side',))
            4436 PRECALL              1
            4440 CALL                 1
            4450 POP_TOP

293:        4452 LOAD_GLOBAL          (NULL + tk)
            4464 LOAD_ATTR            (StringVar)
            4474 LOAD_CONST           ("就绪")
            4476 KW_NAMES             (('value',))
            4478 PRECALL              1
            4482 CALL                 1
            4492 LOAD_FAST            (self)
            4494 STORE_ATTR           (status_var)

294:        4504 LOAD_GLOBAL          (NULL + ttk)
            4516 LOAD_ATTR            (Label)
            4526 LOAD_FAST            (act)
            4528 LOAD_FAST            (self)
            4530 LOAD_ATTR            (status_var)
            4540 LOAD_CONST           ("Sub.TLabel")
            4542 KW_NAMES             (('textvariable', 'style'))
            4544 PRECALL              3
            4548 CALL                 3
            4558 LOAD_METHOD          (pack)
            4580 LOAD_GLOBAL          (tk)
            4592 LOAD_ATTR            (RIGHT)
            4602 KW_NAMES             (('side',))
            4604 PRECALL              1
            4608 CALL                 1
            4618 POP_TOP

297:        4620 LOAD_GLOBAL          (NULL + ttk)
            4632 LOAD_ATTR            (LabelFrame)
            4642 LOAD_FAST            (self)
            4644 LOAD_CONST           ("结果 / 日志")
            4646 LOAD_CONST           (8)
            4648 KW_NAMES             (('text', 'padding'))
            4650 PRECALL              3
            4654 CALL                 3
            4664 STORE_FAST           (logf)

298:        4666 LOAD_FAST            (logf)
            4668 LOAD_METHOD          (pack)
            4690 LOAD_GLOBAL          (tk)
            4702 LOAD_ATTR            (BOTH)
            4712 LOAD_CONST           (True)
            4714 LOAD_CONST           (16)
            4716 LOAD_CONST           ((4, 16))
            4718 KW_NAMES             (('fill', 'expand', 'padx', 'pady'))
            4720 PRECALL              4
            4724 CALL                 4
            4734 POP_TOP

299:        4736 LOAD_GLOBAL          (NULL + tk)
            4748 LOAD_ATTR            (Text)
            4758 LOAD_FAST            (logf)
            4760 LOAD_CONST           (10)
            4762 LOAD_CONST           (('Consolas', 10))
            4764 LOAD_CONST           ("#fbfcfe")
            4766 LOAD_CONST           ("#26374a")
            4768 LOAD_GLOBAL          (tk)
            4780 LOAD_ATTR            (NONE)
            4790 KW_NAMES             (('height', 'font', 'bg', 'fg', 'wrap'))
            4792 PRECALL              6
            4796 CALL                 6
            4806 LOAD_FAST            (self)
            4808 STORE_ATTR           (log)

300:        4818 LOAD_FAST            (self)
            4820 LOAD_ATTR            (log)
            4830 LOAD_METHOD          (pack)
            4852 LOAD_GLOBAL          (tk)
            4864 LOAD_ATTR            (BOTH)
            4874 LOAD_CONST           (True)
            4876 LOAD_GLOBAL          (tk)
            4888 LOAD_ATTR            (LEFT)
            4898 KW_NAMES             (('fill', 'expand', 'side'))
            4900 PRECALL              3
            4904 CALL                 3
            4914 POP_TOP

301:        4916 LOAD_GLOBAL          (NULL + ttk)
            4928 LOAD_ATTR            (Scrollbar)
            4938 LOAD_FAST            (logf)
            4940 LOAD_FAST            (self)
            4942 LOAD_ATTR            (log)
            4952 LOAD_ATTR            (yview)
            4962 KW_NAMES             (('command',))
            4964 PRECALL              2
            4968 CALL                 2
            4978 STORE_FAST           (sb)

302:        4980 LOAD_FAST            (sb)
            4982 LOAD_METHOD          (pack)
            5004 LOAD_GLOBAL          (tk)
            5016 LOAD_ATTR            (RIGHT)
            5026 LOAD_GLOBAL          (tk)
            5038 LOAD_ATTR            (Y)
            5048 KW_NAMES             (('side', 'fill'))
            5050 PRECALL              2
            5054 CALL                 2
            5064 POP_TOP

303:        5066 LOAD_FAST            (self)
            5068 LOAD_ATTR            (log)
            5078 LOAD_METHOD          (config)
            5100 LOAD_FAST            (sb)
            5102 LOAD_ATTR            (set)
            5112 KW_NAMES             (('yscrollcommand',))
            5114 PRECALL              1
            5118 CALL                 1
            5128 POP_TOP

306:        5130 LOAD_FAST            (self)
            5132 LOAD_METHOD          (add_condition)
            5154 PRECALL              0
            5158 CALL                 0
            5168 POP_TOP

307:        5170 LOAD_FAST            (self)
            5172 LOAD_METHOD          (add_condition)
            5194 PRECALL              0
            5198 CALL                 0
            5208 POP_TOP
            5210 LOAD_CONST           (None)
            5212 RETURN_VALUE


# Method Name:       _browse_save
# Filename:          app.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  2
# Stack size:        8
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        309
# Constants:
#    0: None
#    1: '选择另存位置'
#    2: '.xlsx'
#    3: '匹配结果.xlsx'
#    4: ('Excel 文件', '*.xlsx')
#    5: ('所有文件', '*.*')
#    6: ('title', 'defaultextension', 'initialfile', 'filetypes')
# Names:
#    0: filedialog
#    1: asksaveasfilename
#    2: os
#    3: path
#    4: basename
#    5: save_path_var
#    6: get
#    7: set
#    8: abspath
# Varnames:
#	self, p
# Positional arguments:
#	self
# Local variables:
#    1: p

309:           0 RESUME               0

310:           2 LOAD_GLOBAL          (NULL + filedialog)
              14 LOAD_ATTR            (asksaveasfilename)

311:          24 LOAD_CONST           ("选择另存位置")

312:          26 LOAD_CONST           (".xlsx")

313:          28 LOAD_GLOBAL          (os)
              40 LOAD_ATTR            (path)
              50 LOAD_METHOD          (basename)
              72 LOAD_FAST            (self)
              74 LOAD_ATTR            (save_path_var)
              84 LOAD_METHOD          (get)
             106 PRECALL              0
             110 CALL                 0
             120 PRECALL              1
             124 CALL                 1
             134 JUMP_IF_TRUE_OR_POP  (to 138)
             136 LOAD_CONST           ("匹配结果.xlsx")

314:     >>  138 LOAD_CONST           (('Excel 文件', '*.xlsx'))
             140 LOAD_CONST           (('所有文件', '*.*'))
             142 BUILD_LIST           2

310:         144 KW_NAMES             (('title', 'defaultextension', 'initialfile', 'filetypes'))
             146 PRECALL              4
             150 CALL                 4
             160 STORE_FAST           (p)

316:         162 LOAD_FAST            (p)
             164 POP_JUMP_FORWARD_IF_FALSE (to 280)

317:         166 LOAD_FAST            (self)
             168 LOAD_ATTR            (save_path_var)
             178 LOAD_METHOD          (set)
             200 LOAD_GLOBAL          (os)
             212 LOAD_ATTR            (path)
             222 LOAD_METHOD          (abspath)
             244 LOAD_FAST            (p)
             246 PRECALL              1
             250 CALL                 1
             260 PRECALL              1
             264 CALL                 1
             274 POP_TOP
             276 LOAD_CONST           (None)
             278 RETURN_VALUE

316:     >>  280 LOAD_CONST           (None)
             282 RETURN_VALUE


# Method Name:       _on_write_mode_change
# Filename:          app.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  1
# Stack size:        3
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        319
# Constants:
#    0: None
#    1: ('state',)
# Names:
#    0: write_original_var
#    1: get
#    2: save_entry
#    3: config
#    4: tk
#    5: DISABLED
#    6: NORMAL
# Varnames:
#	self
# Positional arguments:
#	self

319:           0 RESUME               0

321:           2 LOAD_FAST            (self)
               4 LOAD_ATTR            (write_original_var)
              14 LOAD_METHOD          (get)
              36 PRECALL              0
              40 CALL                 0
              50 POP_JUMP_FORWARD_IF_FALSE (to 130)

322:          52 LOAD_FAST            (self)
              54 LOAD_ATTR            (save_entry)
              64 LOAD_METHOD          (config)
              86 LOAD_GLOBAL          (tk)
              98 LOAD_ATTR            (DISABLED)
             108 KW_NAMES             (('state',))
             110 PRECALL              1
             114 CALL                 1
             124 POP_TOP
             126 LOAD_CONST           (None)
             128 RETURN_VALUE

324:     >>  130 LOAD_FAST            (self)
             132 LOAD_ATTR            (save_entry)
             142 LOAD_METHOD          (config)
             164 LOAD_GLOBAL          (tk)
             176 LOAD_ATTR            (NORMAL)
             186 KW_NAMES             (('state',))
             188 PRECALL              1
             192 CALL                 1
             202 POP_TOP
             204 LOAD_CONST           (None)
             206 RETURN_VALUE


# Method Name:       _a_opts
# Filename:          app.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  1
# Stack size:        2
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        327
# Constants:
#    0: None
# Names:
#    0: target_panel
#    1: column_options
# Varnames:
#	self
# Positional arguments:
#	self

327:           0 RESUME               0

328:           2 LOAD_FAST            (self)
               4 LOAD_ATTR            (target_panel)
              14 LOAD_METHOD          (column_options)
              36 PRECALL              0
              40 CALL                 0
              50 RETURN_VALUE


# Method Name:       _b_opts
# Filename:          app.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  1
# Stack size:        2
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        330
# Constants:
#    0: None
# Names:
#    0: source_panel
#    1: column_options
# Varnames:
#	self
# Positional arguments:
#	self

330:           0 RESUME               0

331:           2 LOAD_FAST            (self)
               4 LOAD_ATTR            (source_panel)
              14 LOAD_METHOD          (column_options)
              36 PRECALL              0
              40 CALL                 0
              50 RETURN_VALUE


# Method Name:       add_condition
# Filename:          app.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  3
# Stack size:        8
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        333
# Constants:
#    0: None
#    1: <Code311 code object <lambda> at 0x24432be0e20, file app.py>, line 337
#    2: 'row'
#    3: ('fill',)
# Names:
#    0: ConditionRow
#    1: cond_container
#    2: _a_opts
#    3: _b_opts
#    4: cond_rows
#    5: append
#    6: pack
#    7: tk
#    8: X
#    9: refresh
# Varnames:
#	self, holder, row
# Positional arguments:
#	self
# Local variables:
#    1: holder
#    2: row
# Cell variables:
#    0: self
               0 MAKE_CELL            (self)

333:           2 RESUME               0

335:           4 BUILD_MAP            0
               6 STORE_FAST           (holder)

336:           8 LOAD_GLOBAL          (NULL + ConditionRow)
              20 LOAD_DEREF           (self)
              22 LOAD_ATTR            (cond_container)
              32 LOAD_DEREF           (self)
              34 LOAD_ATTR            (_a_opts)
              44 LOAD_DEREF           (self)
              46 LOAD_ATTR            (_b_opts)

337:          56 LOAD_FAST            (holder)
              58 BUILD_TUPLE          1
              60 LOAD_CLOSURE         (self)
              62 BUILD_TUPLE          1
              64 LOAD_CONST           (<Code311 code object <lambda> at 0x24432be0e20, file app.py>, line 337)
              66 MAKE_FUNCTION        (default, closure)

336:          68 PRECALL              4
              72 CALL                 4
              82 STORE_FAST           (row)

338:          84 LOAD_FAST            (row)
              86 LOAD_FAST            (holder)
              88 LOAD_CONST           ("row")
              90 STORE_SUBSCR

339:          94 LOAD_DEREF           (self)
              96 LOAD_ATTR            (cond_rows)
             106 LOAD_METHOD          (append)
             128 LOAD_FAST            (row)
             130 PRECALL              1
             134 CALL                 1
             144 POP_TOP

340:         146 LOAD_FAST            (row)
             148 LOAD_METHOD          (pack)
             170 LOAD_GLOBAL          (tk)
             182 LOAD_ATTR            (X)
             192 KW_NAMES             (('fill',))
             194 PRECALL              1
             198 CALL                 1
             208 POP_TOP

341:         210 LOAD_FAST            (row)
             212 LOAD_METHOD          (refresh)
             234 PRECALL              0
             238 CALL                 0
             248 POP_TOP
             250 LOAD_CONST           (None)
             252 RETURN_VALUE


# Method Name:       _remove_condition
# Filename:          app.py
# Argument count:    2
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  2
# Stack size:        3
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        343
# Constants:
#    0: None
# Names:
#    0: cond_rows
#    1: destroy
#    2: remove
# Varnames:
#	self, row
# Positional arguments:
#	self, row

343:           0 RESUME               0

344:           2 LOAD_FAST            (row)
               4 LOAD_FAST            (self)
               6 LOAD_ATTR            (cond_rows)
              16 CONTAINS_OP          (in)
              18 POP_JUMP_FORWARD_IF_FALSE (to 116)

345:          20 LOAD_FAST            (row)
              22 LOAD_METHOD          (destroy)
              44 PRECALL              0
              48 CALL                 0
              58 POP_TOP

346:          60 LOAD_FAST            (self)
              62 LOAD_ATTR            (cond_rows)
              72 LOAD_METHOD          (remove)
              94 LOAD_FAST            (row)
              96 PRECALL              1
             100 CALL                 1
             110 POP_TOP
             112 LOAD_CONST           (None)
             114 RETURN_VALUE

344:     >>  116 LOAD_CONST           (None)
             118 RETURN_VALUE


# Method Name:       remove_last_condition
# Filename:          app.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  2
# Stack size:        2
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        348
# Constants:
#    0: None
#    1: -1
# Names:
#    0: cond_rows
#    1: destroy
#    2: pop
# Varnames:
#	self, row
# Positional arguments:
#	self
# Local variables:
#    1: row

348:           0 RESUME               0

349:           2 LOAD_FAST            (self)
               4 LOAD_ATTR            (cond_rows)
              14 POP_JUMP_FORWARD_IF_FALSE (to 136)

350:          16 LOAD_FAST            (self)
              18 LOAD_ATTR            (cond_rows)
              28 LOAD_CONST           (-1)
              30 BINARY_SUBSCR
              40 STORE_FAST           (row)

351:          42 LOAD_FAST            (row)
              44 LOAD_METHOD          (destroy)
              66 PRECALL              0
              70 CALL                 0
              80 POP_TOP

352:          82 LOAD_FAST            (self)
              84 LOAD_ATTR            (cond_rows)
              94 LOAD_METHOD          (pop)
             116 PRECALL              0
             120 CALL                 0
             130 POP_TOP
             132 LOAD_CONST           (None)
             134 RETURN_VALUE

349:     >>  136 LOAD_CONST           (None)
             138 RETURN_VALUE


# Method Name:       _full_col_display
# Filename:          app.py
# Argument count:    2
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  8
# Stack size:        7
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        354
# Constants:
#    0: "A~Z 的显示项：有内容的列显示 '字母（内容）'，空列只显示字母。"
#    1: 0
#    2: ('idx_to_col',)
#    3: <Code311 code object <dictcomp> at 0x24432be1260, file app.py>, line 357
#    4: 1
#    5: 27
#    6: ''
#    7: '（'
#    8: '）'
# Names:
#    0: matcher_core
#    1: idx_to_col
#    2: headers
#    3: range
#    4: get
#    5: append
# Varnames:
#	self, panel, idx_to_col, hmap, out, i, letter, text
# Positional arguments:
#	self, panel
# Local variables:
#    2: idx_to_col
#    3: hmap
#    4: out
#    5: i
#    6: letter
#    7: text

354:           0 RESUME               0

356:           2 LOAD_CONST           (0)
               4 LOAD_CONST           (('idx_to_col',))
               6 IMPORT_NAME          (matcher_core)
               8 IMPORT_FROM          (idx_to_col)
              10 STORE_FAST           (idx_to_col)
              12 POP_TOP

357:          14 LOAD_CONST           (<Code311 code object <dictcomp> at 0x24432be1260, file app.py>, line 357)
              16 MAKE_FUNCTION        (No arguments)
              18 LOAD_FAST            (panel)
              20 LOAD_ATTR            (headers)
              30 GET_ITER
              32 PRECALL              0
              36 CALL                 0
              46 STORE_FAST           (hmap)

358:          48 BUILD_LIST           0
              50 STORE_FAST           (out)

359:          52 LOAD_GLOBAL          (NULL + range)
              64 LOAD_CONST           (1)
              66 LOAD_CONST           (27)
              68 PRECALL              2
              72 CALL                 2
              82 GET_ITER
              84 FOR_ITER             (to 218)
              86 STORE_FAST           (i)

360:          88 PUSH_NULL
              90 LOAD_FAST            (idx_to_col)
              92 LOAD_FAST            (i)
              94 PRECALL              1
              98 CALL                 1
             108 STORE_FAST           (letter)

361:         110 LOAD_FAST            (hmap)
             112 LOAD_METHOD          (get)
             134 LOAD_FAST            (letter)
             136 LOAD_CONST           ("")
             138 PRECALL              2
             142 CALL                 2
             152 STORE_FAST           (text)

362:         154 LOAD_FAST            (out)
             156 LOAD_METHOD          (append)
             178 LOAD_FAST            (text)
             180 POP_JUMP_FORWARD_IF_FALSE (to 198)
             182 LOAD_FAST            (letter)
             184 FORMAT_VALUE         0
             186 LOAD_CONST           ("（")
             188 LOAD_FAST            (text)
             190 FORMAT_VALUE         0
             192 LOAD_CONST           ("）")
             194 BUILD_STRING         4
             196 JUMP_FORWARD         (to 200)
         >>  198 LOAD_FAST            (letter)
         >>  200 PRECALL              1
             204 CALL                 1
             214 POP_TOP
             216 JUMP_BACKWARD        (to 84)

363:     >>  218 LOAD_FAST            (out)
             220 RETURN_VALUE


# Method Name:       _display_for
# Filename:          app.py
# Argument count:    3
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  4
# Stack size:        5
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        365
# Constants:
#    0: '找到某列字母对应的显示项（带内容优先）。'
#    1: '（'
# Names:
#    0: _full_col_display
#    1: startswith
# Varnames:
#	self, panel, letter, opt
# Positional arguments:
#	self, panel, letter
# Local variables:
#    3: opt

365:           0 RESUME               0

367:           2 LOAD_FAST            (self)
               4 LOAD_METHOD          (_full_col_display)
              26 LOAD_FAST            (panel)
              28 PRECALL              1
              32 CALL                 1
              42 GET_ITER
              44 FOR_ITER             (to 118)
              46 STORE_FAST           (opt)

368:          48 LOAD_FAST            (opt)
              50 LOAD_FAST            (letter)
              52 COMPARE_OP           (==)
              58 POP_JUMP_FORWARD_IF_TRUE (to 108)
              60 LOAD_FAST            (opt)
              62 LOAD_METHOD          (startswith)
              84 LOAD_FAST            (letter)
              86 LOAD_CONST           ("（")
              88 BINARY_OP            (+)
              92 PRECALL              1
              96 CALL                 1
             106 POP_JUMP_FORWARD_IF_FALSE (to 116)

369:     >>  108 LOAD_FAST            (opt)
             110 SWAP                 (TOS <-> TOS1)
             112 POP_TOP
             114 RETURN_VALUE

368:     >>  116 JUMP_BACKWARD        (to 44)

370:     >>  118 LOAD_FAST            (letter)
             120 RETURN_VALUE


# Method Name:       _on_file_loaded
# Filename:          app.py
# Argument count:    2
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  8
# Stack size:        12
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        372
# Constants:
#    0: None
#    1: 'values'
#    2: 0
#    3: ('idx_to_col',)
#    4: <Code311 code object <listcomp> at 0x24432be1590, file app.py>, line 382
#    5: 1
#    6: <Code311 code object <listcomp> at 0x24432be16a0, file app.py>, line 386
#    7: 'E'
#    8: ''
#    9: ('text',)
#   10: '已载入 '
#   11: ': '
#   12: '  (工作表: '
#   13: ', 列数: '
#   14: ')'
# Names:
#    0: cond_rows
#    1: refresh
#    2: _b_opts
#    3: value_combo
#    4: _full_col_display
#    5: target_panel
#    6: target_col_combo
#    7: headers
#    8: target_col_var
#    9: get
#   10: matcher_core
#   11: idx_to_col
#   12: max
#   13: set
#   14: _display_for
#   15: source_panel
#   16: value_var
#   17: cond_hint_lbl
#   18: config
#   19: _log
#   20: role
#   21: os
#   22: path
#   23: basename
#   24: sheet
#   25: len
# Varnames:
#	self, panel, row, idx_to_col, used, next_col, letters, pick
# Positional arguments:
#	self, panel
# Local variables:
#    2: row
#    3: idx_to_col
#    4: used
#    5: next_col
#    6: letters
#    7: pick

372:           0 RESUME               0

374:           2 LOAD_FAST            (self)
               4 LOAD_ATTR            (cond_rows)
              14 GET_ITER
              16 FOR_ITER             (to 62)
              18 STORE_FAST           (row)

375:          20 LOAD_FAST            (row)
              22 LOAD_METHOD          (refresh)
              44 PRECALL              0
              48 CALL                 0
              58 POP_TOP
              60 JUMP_BACKWARD        (to 16)

376:     >>   62 LOAD_FAST            (self)
              64 LOAD_METHOD          (_b_opts)
              86 PRECALL              0
              90 CALL                 0
             100 LOAD_FAST            (self)
             102 LOAD_ATTR            (value_combo)
             112 LOAD_CONST           ("values")
             114 STORE_SUBSCR

378:         118 LOAD_FAST            (self)
             120 LOAD_METHOD          (_full_col_display)
             142 LOAD_FAST            (self)
             144 LOAD_ATTR            (target_panel)
             154 PRECALL              1
             158 CALL                 1
             168 LOAD_FAST            (self)
             170 LOAD_ATTR            (target_col_combo)
             180 LOAD_CONST           ("values")
             182 STORE_SUBSCR

379:         186 LOAD_FAST            (self)
             188 LOAD_ATTR            (target_panel)
             198 LOAD_ATTR            (headers)
             208 POP_JUMP_FORWARD_IF_FALSE (to 480)
             210 LOAD_FAST            (self)
             212 LOAD_ATTR            (target_col_var)
             222 LOAD_METHOD          (get)
             244 PRECALL              0
             248 CALL                 0
             258 POP_JUMP_FORWARD_IF_TRUE (to 480)

381:         260 LOAD_CONST           (0)
             262 LOAD_CONST           (('idx_to_col',))
             264 IMPORT_NAME          (matcher_core)
             266 IMPORT_FROM          (idx_to_col)
             268 STORE_FAST           (idx_to_col)
             270 POP_TOP

382:         272 LOAD_CONST           (<Code311 code object <listcomp> at 0x24432be1590, file app.py>, line 382)
             274 MAKE_FUNCTION        (No arguments)
             276 LOAD_FAST            (self)
             278 LOAD_ATTR            (target_panel)
             288 LOAD_ATTR            (headers)
             298 GET_ITER
             300 PRECALL              0
             304 CALL                 0
             314 STORE_FAST           (used)

383:         316 PUSH_NULL
             318 LOAD_FAST            (idx_to_col)
             320 LOAD_FAST            (used)
             322 POP_JUMP_FORWARD_IF_FALSE (to 354)
             324 LOAD_GLOBAL          (NULL + max)
             336 LOAD_FAST            (used)
             338 PRECALL              1
             342 CALL                 1
             352 JUMP_FORWARD         (to 356)
         >>  354 LOAD_CONST           (0)
         >>  356 LOAD_CONST           (1)
             358 BINARY_OP            (+)
             362 PRECALL              1
             366 CALL                 1
             376 STORE_FAST           (next_col)

384:         378 LOAD_FAST            (self)
             380 LOAD_ATTR            (target_col_var)
             390 LOAD_METHOD          (set)
             412 LOAD_FAST            (self)
             414 LOAD_METHOD          (_display_for)
             436 LOAD_FAST            (self)
             438 LOAD_ATTR            (target_panel)
             448 LOAD_FAST            (next_col)
             450 PRECALL              2
             454 CALL                 2
             464 PRECALL              1
             468 CALL                 1
             478 POP_TOP

385:     >>  480 LOAD_FAST            (self)
             482 LOAD_ATTR            (source_panel)
             492 LOAD_ATTR            (headers)
             502 POP_JUMP_FORWARD_IF_FALSE (to 736)
             504 LOAD_FAST            (self)
             506 LOAD_ATTR            (value_var)
             516 LOAD_METHOD          (get)
             538 PRECALL              0
             542 CALL                 0
             552 POP_JUMP_FORWARD_IF_TRUE (to 736)

386:         554 LOAD_CONST           (<Code311 code object <listcomp> at 0x24432be16a0, file app.py>, line 386)
             556 MAKE_FUNCTION        (No arguments)
             558 LOAD_FAST            (self)
             560 LOAD_ATTR            (source_panel)
             570 LOAD_ATTR            (headers)
             580 GET_ITER
             582 PRECALL              0
             586 CALL                 0
             596 STORE_FAST           (letters)

387:         598 LOAD_CONST           ("E")
             600 LOAD_FAST            (letters)
             602 CONTAINS_OP          (in)
             604 POP_JUMP_FORWARD_IF_FALSE (to 610)
             606 LOAD_CONST           ("E")
             608 JUMP_FORWARD         (to 632)
         >>  610 LOAD_FAST            (letters)
             612 POP_JUMP_FORWARD_IF_FALSE (to 630)
             614 LOAD_FAST            (letters)
             616 LOAD_CONST           (0)
             618 BINARY_SUBSCR
             628 JUMP_FORWARD         (to 632)
         >>  630 LOAD_CONST           ("")
         >>  632 STORE_FAST           (pick)

388:         634 LOAD_FAST            (self)
             636 LOAD_ATTR            (value_var)
             646 LOAD_METHOD          (set)
             668 LOAD_FAST            (self)
             670 LOAD_METHOD          (_display_for)
             692 LOAD_FAST            (self)
             694 LOAD_ATTR            (source_panel)
             704 LOAD_FAST            (pick)
             706 PRECALL              2
             710 CALL                 2
             720 PRECALL              1
             724 CALL                 1
             734 POP_TOP

389:     >>  736 LOAD_FAST            (self)
             738 LOAD_ATTR            (cond_hint_lbl)
             748 LOAD_METHOD          (config)
             770 LOAD_CONST           ("")
             772 KW_NAMES             (('text',))
             774 PRECALL              1
             778 CALL                 1
             788 POP_TOP

390:         790 LOAD_FAST            (self)
             792 LOAD_METHOD          (_log)
             814 LOAD_CONST           ("已载入 ")
             816 LOAD_FAST            (panel)
             818 LOAD_ATTR            (role)
             828 FORMAT_VALUE         0
             830 LOAD_CONST           (": ")
             832 LOAD_GLOBAL          (os)
             844 LOAD_ATTR            (path)
             854 LOAD_METHOD          (basename)
             876 LOAD_FAST            (panel)
             878 LOAD_ATTR            (path)
             888 PRECALL              1
             892 CALL                 1
             902 FORMAT_VALUE         0
             904 LOAD_CONST           ("  (工作表: ")

391:         906 LOAD_FAST            (panel)
             908 LOAD_ATTR            (sheet)

390:         918 FORMAT_VALUE         0
             920 LOAD_CONST           (", 列数: ")

391:         922 LOAD_GLOBAL          (NULL + len)
             934 LOAD_FAST            (panel)
             936 LOAD_ATTR            (headers)
             946 PRECALL              1
             950 CALL                 1

390:         960 FORMAT_VALUE         0
             962 LOAD_CONST           (")")
             964 BUILD_STRING         9
             966 PRECALL              1
             970 CALL                 1
             980 POP_TOP
             982 LOAD_CONST           (None)
             984 RETURN_VALUE


# Method Name:       build_config
# Filename:          app.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  9
# Stack size:        17
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        394
# Constants:
#    0: None
#    1: '缺少文件'
#    2: '请先载入目标表和数据源表两个 Excel 文件。'
#    3: '缺少条件'
#    4: '请至少设置一组匹配条件（选择两列）。'
#    5: '缺少列'
#    6: '请填写取值列和写入列。'
#    7: '列字母无效'
#    8: '列名请填 A、B、C 这样的字母。'
#    9: <Code311 code object <listcomp> at 0x24432be18c0, file app.py>, line 425
#   10: <Code311 code object <listcomp> at 0x24432be19d0, file app.py>, line 426
#   11: 'sequential'
#   12: ('a_path', 'b_path', 'a_sheet', 'b_sheet', 'a_key_cols', 'b_key_cols', 'b_value_col', 'a_target_col', 'a_header_rows', 'b_header_rows', 'duplicate_policy', 'ignore_case', 'trim', 'overwrite_target')
# Names:
#    0: target_panel
#    1: path
#    2: source_panel
#    3: messagebox
#    4: showwarning
#    5: cond_rows
#    6: get_pair
#    7: col_letter_from_display
#    8: append
#    9: value_var
#   10: get
#   11: strip
#   12: upper
#   13: target_col_var
#   14: col_to_idx
#   15: Exception
#   16: MatchConfig
#   17: sheet
#   18: header_rows
#   19: ignorecase_var
#   20: overwrite_var
# Varnames:
#	self, pairs, row, a, b, a_letter, b_letter, val_col, tgt_col
# Positional arguments:
#	self
# Local variables:
#    1: pairs
#    2: row
#    3: a
#    4: b
#    5: a_letter
#    6: b_letter
#    7: val_col
#    8: tgt_col

394:           0 RESUME               0

395:           2 LOAD_FAST            (self)
               4 LOAD_ATTR            (target_panel)
              14 LOAD_ATTR            (path)
              24 POP_JUMP_FORWARD_IF_FALSE (to 50)
              26 LOAD_FAST            (self)
              28 LOAD_ATTR            (source_panel)
              38 LOAD_ATTR            (path)
              48 POP_JUMP_FORWARD_IF_TRUE (to 96)

396:     >>   50 LOAD_GLOBAL          (NULL + messagebox)
              62 LOAD_ATTR            (showwarning)
              72 LOAD_CONST           ("缺少文件")
              74 LOAD_CONST           ("请先载入目标表和数据源表两个 Excel 文件。")
              76 PRECALL              2
              80 CALL                 2
              90 POP_TOP

397:          92 LOAD_CONST           (None)
              94 RETURN_VALUE

398:     >>   96 BUILD_LIST           0
              98 STORE_FAST           (pairs)

399:         100 LOAD_FAST            (self)
             102 LOAD_ATTR            (cond_rows)
             112 GET_ITER
             114 FOR_ITER             (to 326)
             116 STORE_FAST           (row)

400:         118 LOAD_FAST            (row)
             120 LOAD_METHOD          (get_pair)
             142 PRECALL              0
             146 CALL                 0
             156 UNPACK_SEQUENCE      2
             160 STORE_FAST           (a)
             162 STORE_FAST           (b)

401:         164 LOAD_FAST            (self)
             166 LOAD_ATTR            (target_panel)
             176 LOAD_METHOD          (col_letter_from_display)
             198 LOAD_FAST            (a)
             200 PRECALL              1
             204 CALL                 1
             214 STORE_FAST           (a_letter)

402:         216 LOAD_FAST            (self)
             218 LOAD_ATTR            (source_panel)
             228 LOAD_METHOD          (col_letter_from_display)
             250 LOAD_FAST            (b)
             252 PRECALL              1
             256 CALL                 1
             266 STORE_FAST           (b_letter)

403:         268 LOAD_FAST            (a_letter)
             270 POP_JUMP_FORWARD_IF_FALSE (to 276)
             272 LOAD_FAST            (b_letter)
             274 POP_JUMP_FORWARD_IF_TRUE (to 278)

404:     >>  276 JUMP_BACKWARD        (to 114)

405:     >>  278 LOAD_FAST            (pairs)
             280 LOAD_METHOD          (append)
             302 LOAD_FAST            (a_letter)
             304 LOAD_FAST            (b_letter)
             306 BUILD_TUPLE          2
             308 PRECALL              1
             312 CALL                 1
             322 POP_TOP
             324 JUMP_BACKWARD        (to 114)

406:     >>  326 LOAD_FAST            (pairs)
             328 POP_JUMP_FORWARD_IF_TRUE (to 376)

407:         330 LOAD_GLOBAL          (NULL + messagebox)
             342 LOAD_ATTR            (showwarning)
             352 LOAD_CONST           ("缺少条件")
             354 LOAD_CONST           ("请至少设置一组匹配条件（选择两列）。")
             356 PRECALL              2
             360 CALL                 2
             370 POP_TOP

408:         372 LOAD_CONST           (None)
             374 RETURN_VALUE

409:     >>  376 LOAD_FAST            (self)
             378 LOAD_ATTR            (source_panel)
             388 LOAD_METHOD          (col_letter_from_display)
             410 LOAD_FAST            (self)
             412 LOAD_ATTR            (value_var)
             422 LOAD_METHOD          (get)
             444 PRECALL              0
             448 CALL                 0
             458 PRECALL              1
             462 CALL                 1
             472 JUMP_IF_TRUE_OR_POP  (to 594)
             474 LOAD_FAST            (self)
             476 LOAD_ATTR            (value_var)
             486 LOAD_METHOD          (get)
             508 PRECALL              0
             512 CALL                 0
             522 LOAD_METHOD          (strip)
             544 PRECALL              0
             548 CALL                 0
             558 LOAD_METHOD          (upper)
             580 PRECALL              0
             584 CALL                 0
         >>  594 STORE_FAST           (val_col)

410:         596 LOAD_FAST            (self)
             598 LOAD_ATTR            (target_panel)
             608 LOAD_METHOD          (col_letter_from_display)
             630 LOAD_FAST            (self)
             632 LOAD_ATTR            (target_col_var)
             642 LOAD_METHOD          (get)
             664 PRECALL              0
             668 CALL                 0
             678 PRECALL              1
             682 CALL                 1
             692 JUMP_IF_TRUE_OR_POP  (to 814)
             694 LOAD_FAST            (self)
             696 LOAD_ATTR            (target_col_var)
             706 LOAD_METHOD          (get)
             728 PRECALL              0
             732 CALL                 0
             742 LOAD_METHOD          (strip)
             764 PRECALL              0
             768 CALL                 0
             778 LOAD_METHOD          (upper)
             800 PRECALL              0
             804 CALL                 0
         >>  814 STORE_FAST           (tgt_col)

411:         816 LOAD_FAST            (val_col)
             818 POP_JUMP_FORWARD_IF_FALSE (to 824)
             820 LOAD_FAST            (tgt_col)
             822 POP_JUMP_FORWARD_IF_TRUE (to 870)

412:     >>  824 LOAD_GLOBAL          (NULL + messagebox)
             836 LOAD_ATTR            (showwarning)
             846 LOAD_CONST           ("缺少列")
             848 LOAD_CONST           ("请填写取值列和写入列。")
             850 PRECALL              2
             854 CALL                 2
             864 POP_TOP

413:         866 LOAD_CONST           (None)
             868 RETURN_VALUE

414:     >>  870 NOP

415:         872 LOAD_GLOBAL          (NULL + col_to_idx)
             884 LOAD_FAST            (tgt_col)
             886 PRECALL              1
             890 CALL                 1
             900 POP_TOP

416:         902 LOAD_GLOBAL          (NULL + col_to_idx)
             914 LOAD_FAST            (val_col)
             916 PRECALL              1
             920 CALL                 1
             930 POP_TOP
             932 JUMP_FORWARD         (to 1010)
             934 PUSH_EXC_INFO

417:         936 LOAD_GLOBAL          (Exception)
             948 CHECK_EXC_MATCH
             950 POP_JUMP_FORWARD_IF_FALSE (to 1002)
             952 POP_TOP

418:         954 LOAD_GLOBAL          (NULL + messagebox)
             966 LOAD_ATTR            (showwarning)
             976 LOAD_CONST           ("列字母无效")
             978 LOAD_CONST           ("列名请填 A、B、C 这样的字母。")
             980 PRECALL              2
             984 CALL                 2
             994 POP_TOP

419:         996 POP_EXCEPT
             998 LOAD_CONST           (None)
            1000 RETURN_VALUE

417:     >> 1002 RERAISE              0
            1004 COPY                 3
            1006 POP_EXCEPT
            1008 RERAISE              1

420:     >> 1010 LOAD_GLOBAL          (NULL + MatchConfig)

421:        1022 LOAD_FAST            (self)
            1024 LOAD_ATTR            (target_panel)
            1034 LOAD_ATTR            (path)

422:        1044 LOAD_FAST            (self)
            1046 LOAD_ATTR            (source_panel)
            1056 LOAD_ATTR            (path)

423:        1066 LOAD_FAST            (self)
            1068 LOAD_ATTR            (target_panel)
            1078 LOAD_ATTR            (sheet)

424:        1088 LOAD_FAST            (self)
            1090 LOAD_ATTR            (source_panel)
            1100 LOAD_ATTR            (sheet)

425:        1110 LOAD_CONST           (<Code311 code object <listcomp> at 0x24432be18c0, file app.py>, line 425)
            1112 MAKE_FUNCTION        (No arguments)
            1114 LOAD_FAST            (pairs)
            1116 GET_ITER
            1118 PRECALL              0
            1122 CALL                 0

426:        1132 LOAD_CONST           (<Code311 code object <listcomp> at 0x24432be19d0, file app.py>, line 426)
            1134 MAKE_FUNCTION        (No arguments)
            1136 LOAD_FAST            (pairs)
            1138 GET_ITER
            1140 PRECALL              0
            1144 CALL                 0

427:        1154 LOAD_FAST            (val_col)

428:        1156 LOAD_FAST            (tgt_col)

429:        1158 LOAD_FAST            (self)
            1160 LOAD_ATTR            (target_panel)
            1170 LOAD_ATTR            (header_rows)

430:        1180 LOAD_FAST            (self)
            1182 LOAD_ATTR            (source_panel)
            1192 LOAD_ATTR            (header_rows)

431:        1202 LOAD_CONST           ("sequential")

432:        1204 LOAD_FAST            (self)
            1206 LOAD_ATTR            (ignorecase_var)
            1216 LOAD_METHOD          (get)
            1238 PRECALL              0
            1242 CALL                 0

433:        1252 LOAD_FAST            (self)
            1254 LOAD_ATTR            (ignorecase_var)
            1264 LOAD_METHOD          (get)
            1286 PRECALL              0
            1290 CALL                 0

434:        1300 LOAD_FAST            (self)
            1302 LOAD_ATTR            (overwrite_var)
            1312 LOAD_METHOD          (get)
            1334 PRECALL              0
            1338 CALL                 0

420:        1348 KW_NAMES             (('a_path', 'b_path', 'a_sheet', 'b_sheet', 'a_key_cols', 'b_key_cols', 'b_value_col', 'a_target_col', 'a_header_rows', 'b_header_rows', 'duplicate_policy', 'ignore_case', 'trim', 'overwrite_target'))
            1350 PRECALL              14
            1354 CALL                 14
            1364 RETURN_VALUE

ExceptionTable:
  872 to 930 -> 934 [0]
  934 to 994 -> 1004 [1] lasti
  1002 to 1002 -> 1004 [1] lasti

# Method Name:       _set_busy
# Filename:          app.py
# Argument count:    2
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  3
# Stack size:        3
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        438
# Constants:
#    0: None
#    1: ('state',)
# Names:
#    0: tk
#    1: DISABLED
#    2: NORMAL
#    3: preview_btn
#    4: config
#    5: run_btn
# Varnames:
#	self, busy, state
# Positional arguments:
#	self, busy
# Local variables:
#    2: state

438:           0 RESUME               0

439:           2 LOAD_FAST            (busy)
               4 POP_JUMP_FORWARD_IF_FALSE (to 30)
               6 LOAD_GLOBAL          (tk)
              18 LOAD_ATTR            (DISABLED)
              28 JUMP_FORWARD         (to 52)
         >>   30 LOAD_GLOBAL          (tk)
              42 LOAD_ATTR            (NORMAL)
         >>   52 STORE_FAST           (state)

440:          54 LOAD_FAST            (self)
              56 LOAD_ATTR            (preview_btn)
              66 LOAD_METHOD          (config)
              88 LOAD_FAST            (state)
              90 KW_NAMES             (('state',))
              92 PRECALL              1
              96 CALL                 1
             106 POP_TOP

441:         108 LOAD_FAST            (self)
             110 LOAD_ATTR            (run_btn)
             120 LOAD_METHOD          (config)
             142 LOAD_FAST            (state)
             144 KW_NAMES             (('state',))
             146 PRECALL              1
             150 CALL                 1
             160 POP_TOP
             162 LOAD_CONST           (None)
             164 RETURN_VALUE


# Method Name:       on_preview
# Filename:          app.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  2
# Stack size:        4
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        443
# Constants:
#    0: None
#    1: True
#    2: '正在预览…'
#    3: '\n=== 预览匹配 ==='
#    4: <Code311 code object work at 0x24432be2030, file app.py>, line 450
#    5: ('target', 'daemon')
# Names:
#    0: build_config
#    1: _set_busy
#    2: status_var
#    3: set
#    4: _log
#    5: threading
#    6: Thread
#    7: start
# Varnames:
#	self, work
# Positional arguments:
#	self
# Local variables:
#    1: work
# Cell variables:
#    0: self
#    1: cfg
               0 MAKE_CELL            (self)
               2 MAKE_CELL            (cfg)

443:           4 RESUME               0

444:           6 LOAD_DEREF           (self)
               8 LOAD_METHOD          (build_config)
              30 PRECALL              0
              34 CALL                 0
              44 STORE_DEREF          (cfg)

445:          46 LOAD_DEREF           (cfg)
              48 POP_JUMP_FORWARD_IF_TRUE (to 54)

446:          50 LOAD_CONST           (None)
              52 RETURN_VALUE

447:     >>   54 LOAD_DEREF           (self)
              56 LOAD_METHOD          (_set_busy)
              78 LOAD_CONST           (True)
              80 PRECALL              1
              84 CALL                 1
              94 POP_TOP

448:          96 LOAD_DEREF           (self)
              98 LOAD_ATTR            (status_var)
             108 LOAD_METHOD          (set)
             130 LOAD_CONST           ("正在预览…")
             132 PRECALL              1
             136 CALL                 1
             146 POP_TOP

449:         148 LOAD_DEREF           (self)
             150 LOAD_METHOD          (_log)
             172 LOAD_CONST           ("\n=== 预览匹配 ===")
             174 PRECALL              1
             178 CALL                 1
             188 POP_TOP

450:         190 LOAD_CLOSURE         (cfg)
             192 LOAD_CLOSURE         (self)
             194 BUILD_TUPLE          2
             196 LOAD_CONST           (<Code311 code object work at 0x24432be2030, file app.py>, line 450)
             198 MAKE_FUNCTION        (closure)
             200 STORE_FAST           (work)

458:         202 LOAD_GLOBAL          (NULL + threading)
             214 LOAD_ATTR            (Thread)
             224 LOAD_FAST            (work)
             226 LOAD_CONST           (True)
             228 KW_NAMES             (('target', 'daemon'))
             230 PRECALL              2
             234 CALL                 2
             244 LOAD_METHOD          (start)
             266 PRECALL              0
             270 CALL                 0
             280 POP_TOP
             282 LOAD_CONST           (None)
             284 RETURN_VALUE


# Method Name:       _show_preview
# Filename:          app.py
# Argument count:    2
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  4
# Stack size:        12
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        460
# Constants:
#    0: None
#    1: 'stats'
#    2: '数据源有效键: '
#    3: 'index_size'
#    4: ' 个（共扫描 '
#    5: 'b_rows'
#    6: ' 行）'
#    7: '目标表数据行: '
#    8: ' | 匹配成功: '
#    9: ' | 未匹配: '
#   10: ' | 空条件跳过: '
#   11: ' | 重复键: '
#   12: '前几行结果：'
#   13: 'previews'
#   14: '  第'
#   15: 'row'
#   16: '行  条件='
#   17: 'keys'
#   18: '  ->  '
#   19: 'result'
# Names:
#    0: _log
#    1: total_rows
#    2: matched
#    3: unmatched
#    4: skipped_empty_key
#    5: ambiguous
# Varnames:
#	self, res, st, p
# Positional arguments:
#	self, res
# Local variables:
#    2: st
#    3: p

460:           0 RESUME               0

461:           2 LOAD_FAST            (res)
               4 LOAD_CONST           ("stats")
               6 BINARY_SUBSCR
              16 STORE_FAST           (st)

462:          18 LOAD_FAST            (self)
              20 LOAD_METHOD          (_log)
              42 LOAD_CONST           ("数据源有效键: ")
              44 LOAD_FAST            (res)
              46 LOAD_CONST           ("index_size")
              48 BINARY_SUBSCR
              58 FORMAT_VALUE         0
              60 LOAD_CONST           (" 个（共扫描 ")
              62 LOAD_FAST            (res)
              64 LOAD_CONST           ("b_rows")
              66 BINARY_SUBSCR
              76 FORMAT_VALUE         0
              78 LOAD_CONST           (" 行）")
              80 BUILD_STRING         5
              82 PRECALL              1
              86 CALL                 1
              96 POP_TOP

463:          98 LOAD_FAST            (self)
             100 LOAD_METHOD          (_log)
             122 LOAD_CONST           ("目标表数据行: ")
             124 LOAD_FAST            (st)
             126 LOAD_ATTR            (total_rows)
             136 FORMAT_VALUE         0
             138 LOAD_CONST           (" | 匹配成功: ")
             140 LOAD_FAST            (st)
             142 LOAD_ATTR            (matched)
             152 FORMAT_VALUE         0
             154 LOAD_CONST           (" | 未匹配: ")

464:         156 LOAD_FAST            (st)
             158 LOAD_ATTR            (unmatched)

463:         168 FORMAT_VALUE         0
             170 LOAD_CONST           (" | 空条件跳过: ")

464:         172 LOAD_FAST            (st)
             174 LOAD_ATTR            (skipped_empty_key)

463:         184 FORMAT_VALUE         0
             186 LOAD_CONST           (" | 重复键: ")

465:         188 LOAD_FAST            (st)
             190 LOAD_ATTR            (ambiguous)

463:         200 FORMAT_VALUE         0
             202 BUILD_STRING         10
             204 PRECALL              1
             208 CALL                 1
             218 POP_TOP

466:         220 LOAD_FAST            (self)
             222 LOAD_METHOD          (_log)
             244 LOAD_CONST           ("前几行结果：")
             246 PRECALL              1
             250 CALL                 1
             260 POP_TOP

467:         262 LOAD_FAST            (res)
             264 LOAD_CONST           ("previews")
             266 BINARY_SUBSCR
             276 GET_ITER
             278 FOR_ITER             (to 380)
             280 STORE_FAST           (p)

468:         282 LOAD_FAST            (self)
             284 LOAD_METHOD          (_log)
             306 LOAD_CONST           ("  第")
             308 LOAD_FAST            (p)
             310 LOAD_CONST           ("row")
             312 BINARY_SUBSCR
             322 FORMAT_VALUE         0
             324 LOAD_CONST           ("行  条件=")
             326 LOAD_FAST            (p)
             328 LOAD_CONST           ("keys")
             330 BINARY_SUBSCR
             340 FORMAT_VALUE         0
             342 LOAD_CONST           ("  ->  ")
             344 LOAD_FAST            (p)
             346 LOAD_CONST           ("result")
             348 BINARY_SUBSCR
             358 FORMAT_VALUE         (!r)
             360 BUILD_STRING         6
             362 PRECALL              1
             366 CALL                 1
             376 POP_TOP
             378 JUMP_BACKWARD        (to 278)

467:     >>  380 LOAD_CONST           (None)
             382 RETURN_VALUE


# Method Name:       on_run
# Filename:          app.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  5
# Stack size:        7
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        470
# Constants:
#    0: None
#    1: '_匹配结果'
#    2: '输出位置冲突'
#    3: '另存位置和目标表是同一个文件。\n请换一个位置，或勾选“写入原表”。'
#    4: True
#    5: '正在匹配…'
#    6: '写入原表'
#    7: '另存'
#    8: '\n=== 开始匹配（'
#    9: '） -> '
#   10: ' ==='
#   11: <Code311 code object work at 0x24432be27a0, file app.py>, line 495
#   12: ('target', 'daemon')
# Names:
#    0: build_config
#    1: write_original_var
#    2: get
#    3: a_path
#    4: save_path_var
#    5: strip
#    6: os
#    7: path
#    8: splitext
#    9: set
#   10: abspath
#   11: lower
#   12: messagebox
#   13: showwarning
#   14: result_path
#   15: _set_busy
#   16: status_var
#   17: _log
#   18: threading
#   19: Thread
#   20: start
# Varnames:
#	self, write_original, base, ext, work
# Positional arguments:
#	self
# Local variables:
#    1: write_original
#    2: base
#    3: ext
#    4: work
# Cell variables:
#    0: self
#    1: cfg
#    2: mode
#    3: out
               0 MAKE_CELL            (self)
               2 MAKE_CELL            (cfg)
               4 MAKE_CELL            (mode)
               6 MAKE_CELL            (out)

470:           8 RESUME               0

471:          10 LOAD_DEREF           (self)
              12 LOAD_METHOD          (build_config)
              34 PRECALL              0
              38 CALL                 0
              48 STORE_DEREF          (cfg)

472:          50 LOAD_DEREF           (cfg)
              52 POP_JUMP_FORWARD_IF_TRUE (to 58)

473:          54 LOAD_CONST           (None)
              56 RETURN_VALUE

475:     >>   58 LOAD_DEREF           (self)
              60 LOAD_ATTR            (write_original_var)
              70 LOAD_METHOD          (get)
              92 PRECALL              0
              96 CALL                 0
             106 STORE_FAST           (write_original)

476:         108 LOAD_FAST            (write_original)
             110 POP_JUMP_FORWARD_IF_FALSE (to 128)

477:         112 LOAD_DEREF           (cfg)
             114 LOAD_ATTR            (a_path)
             124 STORE_DEREF          (out)
             126 JUMP_FORWARD         (to 566)

479:     >>  128 LOAD_DEREF           (self)
             130 LOAD_ATTR            (save_path_var)
             140 LOAD_METHOD          (get)
             162 PRECALL              0
             166 CALL                 0
             176 LOAD_METHOD          (strip)
             198 PRECALL              0
             202 CALL                 0
             212 STORE_DEREF          (out)

480:         214 LOAD_DEREF           (out)
             216 POP_JUMP_FORWARD_IF_TRUE (to 364)

482:         218 LOAD_GLOBAL          (os)
             230 LOAD_ATTR            (path)
             240 LOAD_METHOD          (splitext)
             262 LOAD_DEREF           (cfg)
             264 LOAD_ATTR            (a_path)
             274 PRECALL              1
             278 CALL                 1
             288 UNPACK_SEQUENCE      2
             292 STORE_FAST           (base)
             294 STORE_FAST           (ext)

483:         296 LOAD_FAST            (base)
             298 LOAD_CONST           ("_匹配结果")
             300 BINARY_OP            (+)
             304 LOAD_FAST            (ext)
             306 BINARY_OP            (+)
             310 STORE_DEREF          (out)

484:         312 LOAD_DEREF           (self)
             314 LOAD_ATTR            (save_path_var)
             324 LOAD_METHOD          (set)
             346 LOAD_DEREF           (out)
             348 PRECALL              1
             352 CALL                 1
             362 POP_TOP

485:     >>  364 LOAD_GLOBAL          (os)
             376 LOAD_ATTR            (path)
             386 LOAD_METHOD          (abspath)
             408 LOAD_DEREF           (out)
             410 PRECALL              1
             414 CALL                 1
             424 STORE_DEREF          (out)

486:         426 LOAD_DEREF           (out)
             428 LOAD_METHOD          (lower)
             450 PRECALL              0
             454 CALL                 0
             464 LOAD_DEREF           (cfg)
             466 LOAD_ATTR            (a_path)
             476 LOAD_METHOD          (lower)
             498 PRECALL              0
             502 CALL                 0
             512 COMPARE_OP           (==)
             518 POP_JUMP_FORWARD_IF_FALSE (to 566)

487:         520 LOAD_GLOBAL          (NULL + messagebox)
             532 LOAD_ATTR            (showwarning)
             542 LOAD_CONST           ("输出位置冲突")

488:         544 LOAD_CONST           ("另存位置和目标表是同一个文件。\n请换一个位置，或勾选“写入原表”。")

487:         546 PRECALL              2
             550 CALL                 2
             560 POP_TOP

489:         562 LOAD_CONST           (None)
             564 RETURN_VALUE

490:     >>  566 LOAD_DEREF           (out)
             568 LOAD_DEREF           (self)
             570 STORE_ATTR           (result_path)

491:         580 LOAD_DEREF           (self)
             582 LOAD_METHOD          (_set_busy)
             604 LOAD_CONST           (True)
             606 PRECALL              1
             610 CALL                 1
             620 POP_TOP

492:         622 LOAD_DEREF           (self)
             624 LOAD_ATTR            (status_var)
             634 LOAD_METHOD          (set)
             656 LOAD_CONST           ("正在匹配…")
             658 PRECALL              1
             662 CALL                 1
             672 POP_TOP

493:         674 LOAD_FAST            (write_original)
             676 POP_JUMP_FORWARD_IF_FALSE (to 682)
             678 LOAD_CONST           ("写入原表")
             680 JUMP_FORWARD         (to 684)
         >>  682 LOAD_CONST           ("另存")
         >>  684 STORE_DEREF          (mode)

494:         686 LOAD_DEREF           (self)
             688 LOAD_METHOD          (_log)
             710 LOAD_CONST           ("\n=== 开始匹配（")
             712 LOAD_DEREF           (mode)
             714 FORMAT_VALUE         0
             716 LOAD_CONST           ("） -> ")
             718 LOAD_DEREF           (out)
             720 FORMAT_VALUE         0
             722 LOAD_CONST           (" ===")
             724 BUILD_STRING         5
             726 PRECALL              1
             730 CALL                 1
             740 POP_TOP

495:         742 LOAD_CLOSURE         (cfg)
             744 LOAD_CLOSURE         (mode)
             746 LOAD_CLOSURE         (out)
             748 LOAD_CLOSURE         (self)
             750 BUILD_TUPLE          4
             752 LOAD_CONST           (<Code311 code object work at 0x24432be27a0, file app.py>, line 495)
             754 MAKE_FUNCTION        (closure)
             756 STORE_FAST           (work)

505:         758 LOAD_GLOBAL          (NULL + threading)
             770 LOAD_ATTR            (Thread)
             780 LOAD_FAST            (work)
             782 LOAD_CONST           (True)
             784 KW_NAMES             (('target', 'daemon'))
             786 PRECALL              2
             790 CALL                 2
             800 LOAD_METHOD          (start)
             822 PRECALL              0
             826 CALL                 0
             836 POP_TOP
             838 LOAD_CONST           (None)
             840 RETURN_VALUE


# Method Name:       _show_done
# Filename:          app.py
# Argument count:    4
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  4
# Stack size:        12
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        507
# Constants:
#    0: None
#    1: '============================================================'
#    2: '✅ 匹配完成（'
#    3: '）：成功写入 '
#    4: ' 行！'
#    5: '   目标表数据行 '
#    6: ' | 匹配到 '
#    7: ' | 未匹配 '
#    8: ' | 空条件跳过 '
#    9: ' | 重复键 '
#   10: '   结果位置：'
# Names:
#    0: _log
#    1: filled
#    2: total_rows
#    3: matched
#    4: unmatched
#    5: skipped_empty_key
#    6: ambiguous
# Varnames:
#	self, stats, out, mode
# Positional arguments:
#	self, stats, out, mode

507:           0 RESUME               0

509:           2 LOAD_FAST            (self)
               4 LOAD_METHOD          (_log)
              26 LOAD_CONST           ("============================================================")
              28 PRECALL              1
              32 CALL                 1
              42 POP_TOP

510:          44 LOAD_FAST            (self)
              46 LOAD_METHOD          (_log)
              68 LOAD_CONST           ("✅ 匹配完成（")
              70 LOAD_FAST            (mode)
              72 FORMAT_VALUE         0
              74 LOAD_CONST           ("）：成功写入 ")
              76 LOAD_FAST            (stats)
              78 LOAD_ATTR            (filled)
              88 FORMAT_VALUE         0
              90 LOAD_CONST           (" 行！")
              92 BUILD_STRING         5
              94 PRECALL              1
              98 CALL                 1
             108 POP_TOP

511:         110 LOAD_FAST            (self)
             112 LOAD_METHOD          (_log)
             134 LOAD_CONST           ("   目标表数据行 ")
             136 LOAD_FAST            (stats)
             138 LOAD_ATTR            (total_rows)
             148 FORMAT_VALUE         0
             150 LOAD_CONST           (" | 匹配到 ")
             152 LOAD_FAST            (stats)
             154 LOAD_ATTR            (matched)
             164 FORMAT_VALUE         0
             166 LOAD_CONST           (" | 未匹配 ")

512:         168 LOAD_FAST            (stats)
             170 LOAD_ATTR            (unmatched)

511:         180 FORMAT_VALUE         0
             182 LOAD_CONST           (" | 空条件跳过 ")

512:         184 LOAD_FAST            (stats)
             186 LOAD_ATTR            (skipped_empty_key)

511:         196 FORMAT_VALUE         0
             198 LOAD_CONST           (" | 重复键 ")

513:         200 LOAD_FAST            (stats)
             202 LOAD_ATTR            (ambiguous)

511:         212 FORMAT_VALUE         0
             214 BUILD_STRING         10
             216 PRECALL              1
             220 CALL                 1
             230 POP_TOP

514:         232 LOAD_FAST            (self)
             234 LOAD_METHOD          (_log)
             256 LOAD_CONST           ("   结果位置：")
             258 LOAD_FAST            (out)
             260 FORMAT_VALUE         0
             262 BUILD_STRING         2
             264 PRECALL              1
             268 CALL                 1
             278 POP_TOP

515:         280 LOAD_FAST            (self)
             282 LOAD_METHOD          (_log)
             304 LOAD_CONST           ("============================================================")
             306 PRECALL              1
             310 CALL                 1
             320 POP_TOP
             322 LOAD_CONST           (None)
             324 RETURN_VALUE


# Method Name:       _log
# Filename:          app.py
# Argument count:    2
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  2
# Stack size:        5
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        517
# Constants:
#    0: None
#    1: '\n'
# Names:
#    0: log
#    1: insert
#    2: tk
#    3: END
#    4: see
# Varnames:
#	self, msg
# Positional arguments:
#	self, msg

517:           0 RESUME               0

518:           2 LOAD_FAST            (self)
               4 LOAD_ATTR            (log)
              14 LOAD_METHOD          (insert)
              36 LOAD_GLOBAL          (tk)
              48 LOAD_ATTR            (END)
              58 LOAD_FAST            (msg)
              60 LOAD_CONST           ("\n")
              62 BINARY_OP            (+)
              66 PRECALL              2
              70 CALL                 2
              80 POP_TOP

519:          82 LOAD_FAST            (self)
              84 LOAD_ATTR            (log)
              94 LOAD_METHOD          (see)
             116 LOAD_GLOBAL          (tk)
             128 LOAD_ATTR            (END)
             138 PRECALL              1
             142 CALL                 1
             152 POP_TOP
             154 LOAD_CONST           (None)
             156 RETURN_VALUE


# Method Name:       <listcomp>
# Filename:          app.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  2
# Stack size:        6
# Flags:             0x01000013 (0x1000000 | NESTED | NEWLOCALS | OPTIMIZED)
# First Line:        550
# Constants:
#    0: 'result'
# Names:
#    0: str
# Varnames:
#	.0, p
# Positional arguments:
#	.0
# Local variables:
#    1: p

550:           0 RESUME               0
               2 BUILD_LIST           0
               4 LOAD_FAST            (.0)
               6 FOR_ITER             (to 54)
               8 STORE_FAST           (p)
              10 LOAD_GLOBAL          (NULL + str)
              22 LOAD_FAST            (p)
              24 LOAD_CONST           ("result")
              26 BINARY_SUBSCR
              36 PRECALL              1
              40 CALL                 1
              50 LIST_APPEND          2
              52 JUMP_BACKWARD        (to 6)
         >>   54 RETURN_VALUE


# Method Name:       <lambda>
# Filename:          app.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  1
# Stack size:        3
# Flags:             0x01000013 (0x1000000 | NESTED | NEWLOCALS | OPTIMIZED)
# First Line:        96
# Constants:
#    0: None
# Names:
#    0: _reload_headers
#    1: on_file_loaded
# Varnames:
#	e
# Positional arguments:
#	e
# Free variables:
#    0: self
               0 COPY_FREE_VARS       1

 96:           2 RESUME               0
               4 LOAD_DEREF           (self)
               6 LOAD_METHOD          (_reload_headers)
              28 PRECALL              0
              32 CALL                 0
              42 POP_TOP
              44 LOAD_DEREF           (self)
              46 LOAD_METHOD          (on_file_loaded)
              68 LOAD_DEREF           (self)
              70 PRECALL              1
              74 CALL                 1
              84 POP_TOP
              86 LOAD_CONST           (None)
              88 RETURN_VALUE


# Method Name:       <listcomp>
# Filename:          app.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  2
# Stack size:        6
# Flags:             0x01000013 (0x1000000 | NESTED | NEWLOCALS | OPTIMIZED)
# First Line:        149
# Constants:
#    0: '（'
#    1: '）'
# Names:
#    0: header
#    1: letter
# Varnames:
#	.0, h
# Positional arguments:
#	.0
# Local variables:
#    1: h

149:           0 RESUME               0
               2 BUILD_LIST           0
               4 LOAD_FAST            (.0)
               6 FOR_ITER             (to 76)
               8 STORE_FAST           (h)
              10 LOAD_FAST            (h)
              12 LOAD_ATTR            (header)
              22 POP_JUMP_FORWARD_IF_FALSE (to 60)
              24 LOAD_FAST            (h)
              26 LOAD_ATTR            (letter)
              36 FORMAT_VALUE         0
              38 LOAD_CONST           ("（")
              40 LOAD_FAST            (h)
              42 LOAD_ATTR            (header)
              52 FORMAT_VALUE         0
              54 LOAD_CONST           ("）")
              56 BUILD_STRING         4
              58 JUMP_FORWARD         (to 72)
         >>   60 LOAD_FAST            (h)
              62 LOAD_ATTR            (letter)
         >>   72 LIST_APPEND          2
              74 JUMP_BACKWARD        (to 6)
         >>   76 RETURN_VALUE


# Method Name:       <lambda>
# Filename:          app.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  1
# Stack size:        5
# Flags:             0x01000013 (0x1000000 | NESTED | NEWLOCALS | OPTIMIZED)
# First Line:        337
# Constants:
#    0: None
#    1: 'row'
# Names:
#    0: _remove_condition
#    1: get
# Varnames:
#	rr
# Positional arguments:
#	rr
# Free variables:
#    0: self
               0 COPY_FREE_VARS       1

337:           2 RESUME               0
               4 LOAD_DEREF           (self)
               6 LOAD_METHOD          (_remove_condition)
              28 LOAD_FAST            (rr)
              30 LOAD_METHOD          (get)
              52 LOAD_CONST           ("row")
              54 PRECALL              1
              58 CALL                 1
              68 PRECALL              1
              72 CALL                 1
              82 RETURN_VALUE


# Method Name:       <dictcomp>
# Filename:          app.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  2
# Stack size:        4
# Flags:             0x01000013 (0x1000000 | NESTED | NEWLOCALS | OPTIMIZED)
# First Line:        357
# Names:
#    0: letter
#    1: header
# Varnames:
#	.0, h
# Positional arguments:
#	.0
# Local variables:
#    1: h

357:           0 RESUME               0
               2 BUILD_MAP            0
               4 LOAD_FAST            (.0)
               6 FOR_ITER             (to 38)
               8 STORE_FAST           (h)
              10 LOAD_FAST            (h)
              12 LOAD_ATTR            (letter)
              22 LOAD_FAST            (h)
              24 LOAD_ATTR            (header)
              34 MAP_ADD              2
              36 JUMP_BACKWARD        (to 6)
         >>   38 RETURN_VALUE


# Method Name:       <listcomp>
# Filename:          app.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  2
# Stack size:        5
# Flags:             0x01000013 (0x1000000 | NESTED | NEWLOCALS | OPTIMIZED)
# First Line:        382
# Names:
#    0: col_to_idx
#    1: letter
# Varnames:
#	.0, h
# Positional arguments:
#	.0
# Local variables:
#    1: h

382:           0 RESUME               0
               2 BUILD_LIST           0
               4 LOAD_FAST            (.0)
               6 FOR_ITER             (to 52)
               8 STORE_FAST           (h)
              10 LOAD_GLOBAL          (NULL + col_to_idx)
              22 LOAD_FAST            (h)
              24 LOAD_ATTR            (letter)
              34 PRECALL              1
              38 CALL                 1
              48 LIST_APPEND          2
              50 JUMP_BACKWARD        (to 6)
         >>   52 RETURN_VALUE


# Method Name:       <listcomp>
# Filename:          app.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  2
# Stack size:        3
# Flags:             0x01000013 (0x1000000 | NESTED | NEWLOCALS | OPTIMIZED)
# First Line:        386
# Names:
#    0: letter
# Varnames:
#	.0, h
# Positional arguments:
#	.0
# Local variables:
#    1: h

386:           0 RESUME               0
               2 BUILD_LIST           0
               4 LOAD_FAST            (.0)
               6 FOR_ITER             (to 26)
               8 STORE_FAST           (h)
              10 LOAD_FAST            (h)
              12 LOAD_ATTR            (letter)
              22 LIST_APPEND          2
              24 JUMP_BACKWARD        (to 6)
         >>   26 RETURN_VALUE


# Method Name:       <listcomp>
# Filename:          app.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  2
# Stack size:        4
# Flags:             0x01000013 (0x1000000 | NESTED | NEWLOCALS | OPTIMIZED)
# First Line:        425
# Constants:
#    0: 0
# Varnames:
#	.0, p
# Positional arguments:
#	.0
# Local variables:
#    1: p

425:           0 RESUME               0
               2 BUILD_LIST           0
               4 LOAD_FAST            (.0)
               6 FOR_ITER             (to 28)
               8 STORE_FAST           (p)
              10 LOAD_FAST            (p)
              12 LOAD_CONST           (0)
              14 BINARY_SUBSCR
              24 LIST_APPEND          2
              26 JUMP_BACKWARD        (to 6)
         >>   28 RETURN_VALUE


# Method Name:       <listcomp>
# Filename:          app.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  2
# Stack size:        4
# Flags:             0x01000013 (0x1000000 | NESTED | NEWLOCALS | OPTIMIZED)
# First Line:        426
# Constants:
#    0: 1
# Varnames:
#	.0, p
# Positional arguments:
#	.0
# Local variables:
#    1: p

426:           0 RESUME               0
               2 BUILD_LIST           0
               4 LOAD_FAST            (.0)
               6 FOR_ITER             (to 28)
               8 STORE_FAST           (p)
              10 LOAD_FAST            (p)
              12 LOAD_CONST           (1)
              14 BINARY_SUBSCR
              24 LIST_APPEND          2
              26 JUMP_BACKWARD        (to 6)
         >>   28 RETURN_VALUE


# Method Name:       work
# Filename:          app.py
# Argument count:    0
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  0
# Stack size:        7
# Flags:             0x01000013 (0x1000000 | NESTED | NEWLOCALS | OPTIMIZED)
# First Line:        450
# Constants:
#    0: None
#    1: 12
#    2: ('max_preview',)
#    3: 0
#    4: <Code311 code object <lambda> at 0x24432be1d00, file app.py>, line 453
#    5: <Code311 code object <lambda> at 0x24432be1e10, file app.py>, line 455
#    6: <Code311 code object <lambda> at 0x24432be1f20, file app.py>, line 457
# Names:
#    0: preview_match
#    1: after
#    2: Exception
# Free variables:
#    0: cfg
#    1: self
# Cell variables:
#    0: e
#    1: res
               0 COPY_FREE_VARS       2
               2 MAKE_CELL            (e)
               4 MAKE_CELL            (res)

450:           6 RESUME               0

451:           8 NOP

452:          10 LOAD_GLOBAL          (NULL + preview_match)
              22 LOAD_DEREF           (cfg)
              24 LOAD_CONST           (12)
              26 KW_NAMES             (('max_preview',))
              28 PRECALL              2
              32 CALL                 2
              42 STORE_DEREF          (res)

453:          44 LOAD_DEREF           (self)
              46 LOAD_METHOD          (after)
              68 LOAD_CONST           (0)
              70 LOAD_CLOSURE         (res)
              72 LOAD_CLOSURE         (self)
              74 BUILD_TUPLE          2
              76 LOAD_CONST           (<Code311 code object <lambda> at 0x24432be1d00, file app.py>, line 453)
              78 MAKE_FUNCTION        (closure)
              80 PRECALL              2
              84 CALL                 2
              94 POP_TOP
              96 JUMP_FORWARD         (to 196)
              98 PUSH_EXC_INFO

454:         100 LOAD_GLOBAL          (Exception)
             112 CHECK_EXC_MATCH
             114 POP_JUMP_FORWARD_IF_FALSE (to 188)
             116 STORE_DEREF          (e)

455:         118 LOAD_DEREF           (self)
             120 LOAD_METHOD          (after)
             142 LOAD_CONST           (0)
             144 LOAD_CLOSURE         (e)
             146 LOAD_CLOSURE         (self)
             148 BUILD_TUPLE          2
             150 LOAD_CONST           (<Code311 code object <lambda> at 0x24432be1e10, file app.py>, line 455)
             152 MAKE_FUNCTION        (closure)
             154 PRECALL              2
             158 CALL                 2
             168 POP_TOP
             170 POP_EXCEPT
             172 LOAD_CONST           (None)
             174 STORE_DEREF          (e)
             176 DELETE_DEREF         (e)
             178 JUMP_FORWARD         (to 196)
             180 LOAD_CONST           (None)
             182 STORE_DEREF          (e)
             184 DELETE_DEREF         (e)
             186 RERAISE              1

454:     >>  188 RERAISE              0
             190 COPY                 3
             192 POP_EXCEPT
             194 RERAISE              1

457:     >>  196 LOAD_DEREF           (self)
             198 LOAD_METHOD          (after)
             220 LOAD_CONST           (0)
             222 LOAD_CLOSURE         (self)
             224 BUILD_TUPLE          1
             226 LOAD_CONST           (<Code311 code object <lambda> at 0x24432be1f20, file app.py>, line 457)
             228 MAKE_FUNCTION        (closure)
             230 PRECALL              2
             234 CALL                 2
             244 POP_TOP
             246 LOAD_CONST           (None)
             248 RETURN_VALUE
             250 PUSH_EXC_INFO
             252 LOAD_DEREF           (self)
             254 LOAD_METHOD          (after)
             276 LOAD_CONST           (0)
             278 LOAD_CLOSURE         (self)
             280 BUILD_TUPLE          1
             282 LOAD_CONST           (<Code311 code object <lambda> at 0x24432be1f20, file app.py>, line 457)
             284 MAKE_FUNCTION        (closure)
             286 PRECALL              2
             290 CALL                 2
             300 POP_TOP
             302 RERAISE              0
             304 COPY                 3
             306 POP_EXCEPT
             308 RERAISE              1

ExceptionTable:
  10 to 94 -> 98 [0]
  96 to 96 -> 250 [0]
  98 to 116 -> 190 [1] lasti
  118 to 168 -> 180 [1] lasti
  170 to 178 -> 250 [0]
  180 to 188 -> 190 [1] lasti
  190 to 194 -> 250 [0]
  250 to 302 -> 304 [1] lasti

# Method Name:       work
# Filename:          app.py
# Argument count:    0
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  0
# Stack size:        7
# Flags:             0x01000013 (0x1000000 | NESTED | NEWLOCALS | OPTIMIZED)
# First Line:        495
# Constants:
#    0: None
#    1: 0
#    2: <Code311 code object <lambda> at 0x24432be2360, file app.py>, line 498
#    3: <Code311 code object <lambda> at 0x24432be2470, file app.py>, line 500
#    4: <Code311 code object <lambda> at 0x24432be2580, file app.py>, line 502
#    5: <Code311 code object <lambda> at 0x24432be2690, file app.py>, line 504
# Names:
#    0: execute_match
#    1: after
#    2: PermissionError
#    3: Exception
# Free variables:
#    0: cfg
#    1: mode
#    2: out
#    3: self
# Cell variables:
#    0: e
#    1: stats
               0 COPY_FREE_VARS       4
               2 MAKE_CELL            (e)
               4 MAKE_CELL            (stats)

495:           6 RESUME               0

496:           8 NOP

497:          10 LOAD_GLOBAL          (NULL + execute_match)
              22 LOAD_DEREF           (cfg)
              24 LOAD_DEREF           (out)
              26 PRECALL              2
              30 CALL                 2
              40 STORE_DEREF          (stats)

498:          42 LOAD_DEREF           (self)
              44 LOAD_METHOD          (after)
              66 LOAD_CONST           (0)
              68 LOAD_CLOSURE         (mode)
              70 LOAD_CLOSURE         (out)
              72 LOAD_CLOSURE         (self)
              74 LOAD_CLOSURE         (stats)
              76 BUILD_TUPLE          4
              78 LOAD_CONST           (<Code311 code object <lambda> at 0x24432be2360, file app.py>, line 498)
              80 MAKE_FUNCTION        (closure)
              82 PRECALL              2
              86 CALL                 2
              96 POP_TOP
              98 JUMP_FORWARD         (to 270)
             100 PUSH_EXC_INFO

499:         102 LOAD_GLOBAL          (PermissionError)
             114 CHECK_EXC_MATCH
             116 POP_JUMP_FORWARD_IF_FALSE (to 174)
             118 POP_TOP

500:         120 LOAD_DEREF           (self)
             122 LOAD_METHOD          (after)
             144 LOAD_CONST           (0)
             146 LOAD_CLOSURE         (self)
             148 BUILD_TUPLE          1
             150 LOAD_CONST           (<Code311 code object <lambda> at 0x24432be2470, file app.py>, line 500)
             152 MAKE_FUNCTION        (closure)
             154 PRECALL              2
             158 CALL                 2
             168 POP_TOP
             170 POP_EXCEPT
             172 JUMP_FORWARD         (to 270)

501:     >>  174 LOAD_GLOBAL          (Exception)
             186 CHECK_EXC_MATCH
             188 POP_JUMP_FORWARD_IF_FALSE (to 262)
             190 STORE_DEREF          (e)

502:         192 LOAD_DEREF           (self)
             194 LOAD_METHOD          (after)
             216 LOAD_CONST           (0)
             218 LOAD_CLOSURE         (e)
             220 LOAD_CLOSURE         (self)
             222 BUILD_TUPLE          2
             224 LOAD_CONST           (<Code311 code object <lambda> at 0x24432be2580, file app.py>, line 502)
             226 MAKE_FUNCTION        (closure)
             228 PRECALL              2
             232 CALL                 2
             242 POP_TOP
             244 POP_EXCEPT
             246 LOAD_CONST           (None)
             248 STORE_DEREF          (e)
             250 DELETE_DEREF         (e)
             252 JUMP_FORWARD         (to 270)
             254 LOAD_CONST           (None)
             256 STORE_DEREF          (e)
             258 DELETE_DEREF         (e)
             260 RERAISE              1

501:     >>  262 RERAISE              0
             264 COPY                 3
             266 POP_EXCEPT
             268 RERAISE              1

504:     >>  270 LOAD_DEREF           (self)
             272 LOAD_METHOD          (after)
             294 LOAD_CONST           (0)
             296 LOAD_CLOSURE         (self)
             298 BUILD_TUPLE          1
             300 LOAD_CONST           (<Code311 code object <lambda> at 0x24432be2690, file app.py>, line 504)
             302 MAKE_FUNCTION        (closure)
             304 PRECALL              2
             308 CALL                 2
             318 POP_TOP
             320 LOAD_CONST           (None)
             322 RETURN_VALUE
             324 PUSH_EXC_INFO
             326 LOAD_DEREF           (self)
             328 LOAD_METHOD          (after)
             350 LOAD_CONST           (0)
             352 LOAD_CLOSURE         (self)
             354 BUILD_TUPLE          1
             356 LOAD_CONST           (<Code311 code object <lambda> at 0x24432be2690, file app.py>, line 504)
             358 MAKE_FUNCTION        (closure)
             360 PRECALL              2
             364 CALL                 2
             374 POP_TOP
             376 RERAISE              0
             378 COPY                 3
             380 POP_EXCEPT
             382 RERAISE              1

ExceptionTable:
  10 to 96 -> 100 [0]
  98 to 98 -> 324 [0]
  100 to 168 -> 264 [1] lasti
  170 to 172 -> 324 [0]
  174 to 190 -> 264 [1] lasti
  192 to 242 -> 254 [1] lasti
  244 to 252 -> 324 [0]
  254 to 262 -> 264 [1] lasti
  264 to 268 -> 324 [0]
  324 to 376 -> 378 [1] lasti

# Method Name:       <lambda>
# Filename:          app.py
# Argument count:    0
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  0
# Stack size:        3
# Flags:             0x01000013 (0x1000000 | NESTED | NEWLOCALS | OPTIMIZED)
# First Line:        453
# Constants:
#    0: None
# Names:
#    0: _show_preview
# Free variables:
#    0: res
#    1: self
               0 COPY_FREE_VARS       2

453:           2 RESUME               0
               4 LOAD_DEREF           (self)
               6 LOAD_METHOD          (_show_preview)
              28 LOAD_DEREF           (res)
              30 PRECALL              1
              34 CALL                 1
              44 RETURN_VALUE


# Method Name:       <lambda>
# Filename:          app.py
# Argument count:    0
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  0
# Stack size:        6
# Flags:             0x01000013 (0x1000000 | NESTED | NEWLOCALS | OPTIMIZED)
# First Line:        455
# Constants:
#    0: None
#    1: '预览出错: '
#    2: '\n'
# Names:
#    0: _log
#    1: repr
#    2: traceback
#    3: format_exc
# Free variables:
#    0: e
#    1: self
               0 COPY_FREE_VARS       2

455:           2 RESUME               0
               4 LOAD_DEREF           (self)
               6 LOAD_METHOD          (_log)
              28 LOAD_CONST           ("预览出错: ")
              30 LOAD_GLOBAL          (NULL + repr)
              42 LOAD_DEREF           (e)
              44 PRECALL              1
              48 CALL                 1
              58 BINARY_OP            (+)
              62 LOAD_CONST           ("\n")
              64 BINARY_OP            (+)
              68 LOAD_GLOBAL          (NULL + traceback)
              80 LOAD_ATTR            (format_exc)
              90 PRECALL              0
              94 CALL                 0
             104 BINARY_OP            (+)
             108 PRECALL              1
             112 CALL                 1
             122 RETURN_VALUE


# Method Name:       <lambda>
# Filename:          app.py
# Argument count:    0
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  0
# Stack size:        4
# Flags:             0x01000013 (0x1000000 | NESTED | NEWLOCALS | OPTIMIZED)
# First Line:        457
# Constants:
#    0: None
#    1: False
#    2: '预览完成'
# Names:
#    0: _set_busy
#    1: status_var
#    2: set
# Free variables:
#    0: self
               0 COPY_FREE_VARS       1

457:           2 RESUME               0
               4 LOAD_DEREF           (self)
               6 LOAD_METHOD          (_set_busy)
              28 LOAD_CONST           (False)
              30 PRECALL              1
              34 CALL                 1
              44 LOAD_DEREF           (self)
              46 LOAD_ATTR            (status_var)
              56 LOAD_METHOD          (set)
              78 LOAD_CONST           ("预览完成")
              80 PRECALL              1
              84 CALL                 1
              94 BUILD_TUPLE          2
              96 RETURN_VALUE


# Method Name:       <lambda>
# Filename:          app.py
# Argument count:    0
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  0
# Stack size:        5
# Flags:             0x01000013 (0x1000000 | NESTED | NEWLOCALS | OPTIMIZED)
# First Line:        498
# Constants:
#    0: None
# Names:
#    0: _show_done
# Free variables:
#    0: mode
#    1: out
#    2: self
#    3: stats
               0 COPY_FREE_VARS       4

498:           2 RESUME               0
               4 LOAD_DEREF           (self)
               6 LOAD_METHOD          (_show_done)
              28 LOAD_DEREF           (stats)
              30 LOAD_DEREF           (out)
              32 LOAD_DEREF           (mode)
              34 PRECALL              3
              38 CALL                 3
              48 RETURN_VALUE


# Method Name:       <lambda>
# Filename:          app.py
# Argument count:    0
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  0
# Stack size:        3
# Flags:             0x01000013 (0x1000000 | NESTED | NEWLOCALS | OPTIMIZED)
# First Line:        500
# Constants:
#    0: None
#    1: '保存失败：目标文件正被占用，请先关闭该 Excel 文件。'
# Names:
#    0: _log
# Free variables:
#    0: self
               0 COPY_FREE_VARS       1

500:           2 RESUME               0
               4 LOAD_DEREF           (self)
               6 LOAD_METHOD          (_log)
              28 LOAD_CONST           ("保存失败：目标文件正被占用，请先关闭该 Excel 文件。")
              30 PRECALL              1
              34 CALL                 1
              44 RETURN_VALUE


# Method Name:       <lambda>
# Filename:          app.py
# Argument count:    0
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  0
# Stack size:        6
# Flags:             0x01000013 (0x1000000 | NESTED | NEWLOCALS | OPTIMIZED)
# First Line:        502
# Constants:
#    0: None
#    1: '匹配出错: '
#    2: '\n'
# Names:
#    0: _log
#    1: repr
#    2: traceback
#    3: format_exc
# Free variables:
#    0: e
#    1: self
               0 COPY_FREE_VARS       2

502:           2 RESUME               0
               4 LOAD_DEREF           (self)
               6 LOAD_METHOD          (_log)
              28 LOAD_CONST           ("匹配出错: ")
              30 LOAD_GLOBAL          (NULL + repr)
              42 LOAD_DEREF           (e)
              44 PRECALL              1
              48 CALL                 1
              58 BINARY_OP            (+)
              62 LOAD_CONST           ("\n")
              64 BINARY_OP            (+)
              68 LOAD_GLOBAL          (NULL + traceback)
              80 LOAD_ATTR            (format_exc)
              90 PRECALL              0
              94 CALL                 0
             104 BINARY_OP            (+)
             108 PRECALL              1
             112 CALL                 1
             122 RETURN_VALUE


# Method Name:       <lambda>
# Filename:          app.py
# Argument count:    0
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  0
# Stack size:        4
# Flags:             0x01000013 (0x1000000 | NESTED | NEWLOCALS | OPTIMIZED)
# First Line:        504
# Constants:
#    0: None
#    1: False
#    2: '完成'
# Names:
#    0: _set_busy
#    1: status_var
#    2: set
# Free variables:
#    0: self
               0 COPY_FREE_VARS       1

504:           2 RESUME               0
               4 LOAD_DEREF           (self)
               6 LOAD_METHOD          (_set_busy)
              28 LOAD_CONST           (False)
              30 PRECALL              1
              34 CALL                 1
              44 LOAD_DEREF           (self)
              46 LOAD_ATTR            (status_var)
              56 LOAD_METHOD          (set)
              78 LOAD_CONST           ("完成")
              80 PRECALL              1
              84 CALL                 1
              94 BUILD_TUPLE          2
              96 RETURN_VALUE

