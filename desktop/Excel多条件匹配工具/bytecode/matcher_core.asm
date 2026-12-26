# pydisasm version 6.3.0
# CPython Python bytecode 3.11 (3495)
#   Disassembled from CPython Python 3.13.14 (main, Jun 11 2026, 04:04:46) [MSC v.1944 64 bit (AMD64)]
# Timestamp in code: 0 (1970-01-01 08:00:00)
# Source code size mod 2**32: 0 bytes
# Method Name:       <module>
# Filename:          matcher_core.py
# Argument count:    0
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  0
# Stack size:        5
# Flags:             0x01000000 (0x1000000)
# First Line:        1
# Constants:
#    0: '多条件表格匹配核心逻辑。\n\n给定目标表(A)与数据源表(B)，按 N 组「A列 <-> B列」条件做等值匹配，\n把 B 表指定「取值列」的值按行写回 A 表指定「写入列」。\n'
#    1: 0
#    2: ('annotations',)
#    3: None
#    4: ('dataclass', 'field')
#    5: ('Any', 'Iterable')
#    6: ('load_workbook',)
#    7: ('get_column_letter', 'column_index_from_string')
#    8: 'col'
#    9: 'str'
#   10: 'return'
#   11: 'int'
#   12: <Code311 code object col_to_idx at 0x106eeb72e40, file matcher_core.py>, line 17
#   13: 'idx'
#   14: <Code311 code object idx_to_col at 0x106eed29810, file matcher_core.py>, line 22
#   15: True
#   16: ('ignore_case', 'trim')
#   17: 'value'
#   18: 'Any'
#   19: 'ignore_case'
#   20: 'bool'
#   21: 'trim'
#   22: <Code311 code object normalize at 0x106eed296d0, file matcher_core.py>, line 26
#   23: <Code311 code object MatchStats at 0x106eed215b0, file matcher_core.py>, line 49
#   24: 'MatchStats'
#   25: <Code311 code object ColumnDef at 0x106eed216e0, file matcher_core.py>, line 59
#   26: 'ColumnDef'
#   27: <Code311 code object MatchConfig at 0x106eed0e7b0, file matcher_core.py>, line 66
#   28: 'MatchConfig'
#   29: 5
#   30: 'path'
#   31: 'sheet'
#   32: 'scan_rows'
#   33: 'list[ColumnDef]'
#   34: <Code311 code object read_headers at 0x106eecbf680, file matcher_core.py>, line 87
#   35: 'list[str]'
#   36: <Code311 code object list_sheets at 0x106eecbf790, file matcher_core.py>, line 115
#   37: 'cfg'
#   38: 'tuple[dict[tuple[str, ...], list[Any]], int]'
#   39: <Code311 code object _build_b_index at 0x106eecbfbd0, file matcher_core.py>, line 123
#   40: 20
#   41: 'max_preview'
#   42: 'dict'
#   43: <Code311 code object preview_match at 0x106eed80160, file matcher_core.py>, line 147
#   44: <Code311 code object ValuePicker at 0x106eed80490, file matcher_core.py>, line 196
#   45: 'ValuePicker'
#   46: 'hits'
#   47: 'list[Any]'
#   48: <Code311 code object _pick at 0x106eed805a0, file matcher_core.py>, line 228
#   49: 'out_path'
#   50: <Code311 code object execute_match at 0x106eed80af0, file matcher_core.py>, line 243
#   51: ('col', 'str', 'return', 'int')
#   52: ('idx', 'int', 'return', 'str')
#   53: ('value', 'Any', 'ignore_case', 'bool', 'trim', 'bool', 'return', 'str')
#   54: (5,)
#   55: ('path', 'str', 'sheet', 'str', 'scan_rows', 'int', 'return', 'list[ColumnDef]')
#   56: ('path', 'str', 'return', 'list[str]')
#   57: ('cfg', 'MatchConfig', 'return', 'tuple[dict[tuple[str, ...], list[Any]], int]')
#   58: (20,)
#   59: ('cfg', 'MatchConfig', 'max_preview', 'int', 'return', 'dict')
#   60: ('hits', 'list[Any]', 'cfg', 'MatchConfig', 'return', 'Any')
#   61: ('cfg', 'MatchConfig', 'out_path', 'str', 'return', 'MatchStats')
# Names:
#    0: __doc__
#    1: __future__
#    2: annotations
#    3: re
#    4: dataclasses
#    5: dataclass
#    6: field
#    7: typing
#    8: Any
#    9: Iterable
#   10: openpyxl
#   11: load_workbook
#   12: openpyxl.utils
#   13: get_column_letter
#   14: column_index_from_string
#   15: col_to_idx
#   16: idx_to_col
#   17: normalize
#   18: MatchStats
#   19: ColumnDef
#   20: MatchConfig
#   21: read_headers
#   22: list_sheets
#   23: _build_b_index
#   24: preview_match
#   25: ValuePicker
#   26: _pick
#   27: execute_match

  0:           0 RESUME               0

  2:           2 LOAD_CONST           ("多条件表格匹配核心逻辑。\n\n给定目标表(A)与数据源表(B)，按 N 组「A列 <-> B列」条件做等值匹配，\n把 B 表指定「取值列」的值按行写回 A 表指定「写入列」。\n")
               4 STORE_NAME           (__doc__)

  7:           6 LOAD_CONST           (0)
               8 LOAD_CONST           (('annotations',))
              10 IMPORT_NAME          (__future__)
              12 IMPORT_FROM          (annotations)
              14 STORE_NAME           (annotations)
              16 POP_TOP

  9:          18 LOAD_CONST           (0)
              20 LOAD_CONST           (None)
              22 IMPORT_NAME          (re)
              24 STORE_NAME           (re)

 10:          26 LOAD_CONST           (0)
              28 LOAD_CONST           (('dataclass', 'field'))
              30 IMPORT_NAME          (dataclasses)
              32 IMPORT_FROM          (dataclass)
              34 STORE_NAME           (dataclass)
              36 IMPORT_FROM          (field)
              38 STORE_NAME           (field)
              40 POP_TOP

 11:          42 LOAD_CONST           (0)
              44 LOAD_CONST           (('Any', 'Iterable'))
              46 IMPORT_NAME          (typing)
              48 IMPORT_FROM          (Any)
              50 STORE_NAME           (Any)
              52 IMPORT_FROM          (Iterable)
              54 STORE_NAME           (Iterable)
              56 POP_TOP

 13:          58 LOAD_CONST           (0)
              60 LOAD_CONST           (('load_workbook',))
              62 IMPORT_NAME          (openpyxl)
              64 IMPORT_FROM          (load_workbook)
              66 STORE_NAME           (load_workbook)
              68 POP_TOP

 14:          70 LOAD_CONST           (0)
              72 LOAD_CONST           (('get_column_letter', 'column_index_from_string'))
              74 IMPORT_NAME          (openpyxl.utils)
              76 IMPORT_FROM          (get_column_letter)
              78 STORE_NAME           (get_column_letter)
              80 IMPORT_FROM          (column_index_from_string)
              82 STORE_NAME           (column_index_from_string)
              84 POP_TOP

 17:          86 LOAD_CONST           (('col', 'str', 'return', 'int'))
              88 LOAD_CONST           (<Code311 code object col_to_idx at 0x106eeb72e40, file matcher_core.py>, line 17)
              90 MAKE_FUNCTION        (annotation)
              92 STORE_NAME           (col_to_idx)

 22:          94 LOAD_CONST           (('idx', 'int', 'return', 'str'))
              96 LOAD_CONST           (<Code311 code object idx_to_col at 0x106eed29810, file matcher_core.py>, line 22)
              98 MAKE_FUNCTION        (annotation)
             100 STORE_NAME           (idx_to_col)

 26:         102 LOAD_CONST           (True)
             104 LOAD_CONST           (True)
             106 LOAD_CONST           (('ignore_case', 'trim'))
             108 BUILD_CONST_KEY_MAP  2
             110 LOAD_CONST           (('value', 'Any', 'ignore_case', 'bool', 'trim', 'bool', 'return', 'str'))
             112 LOAD_CONST           (<Code311 code object normalize at 0x106eed296d0, file matcher_core.py>, line 26)
             114 MAKE_FUNCTION        (keyword-only, annotation)
             116 STORE_NAME           (normalize)

 49:         118 LOAD_NAME            (dataclass)

 50:         120 PUSH_NULL
             122 LOAD_BUILD_CLASS
             124 LOAD_CONST           (<Code311 code object MatchStats at 0x106eed215b0, file matcher_core.py>, line 49)
             126 MAKE_FUNCTION        (No arguments)
             128 LOAD_CONST           ("MatchStats")
             130 PRECALL              2
             134 CALL                 2

 49:         144 PRECALL              0
             148 CALL                 0

 50:         158 STORE_NAME           (MatchStats)

 59:         160 LOAD_NAME            (dataclass)

 60:         162 PUSH_NULL
             164 LOAD_BUILD_CLASS
             166 LOAD_CONST           (<Code311 code object ColumnDef at 0x106eed216e0, file matcher_core.py>, line 59)
             168 MAKE_FUNCTION        (No arguments)
             170 LOAD_CONST           ("ColumnDef")
             172 PRECALL              2
             176 CALL                 2

 59:         186 PRECALL              0
             190 CALL                 0

 60:         200 STORE_NAME           (ColumnDef)

 66:         202 LOAD_NAME            (dataclass)

 67:         204 PUSH_NULL
             206 LOAD_BUILD_CLASS
             208 LOAD_CONST           (<Code311 code object MatchConfig at 0x106eed0e7b0, file matcher_core.py>, line 66)
             210 MAKE_FUNCTION        (No arguments)
             212 LOAD_CONST           ("MatchConfig")
             214 PRECALL              2
             218 CALL                 2

 66:         228 PRECALL              0
             232 CALL                 0

 67:         242 STORE_NAME           (MatchConfig)

 87:         244 LOAD_CONST           ((5,))
             246 LOAD_CONST           (('path', 'str', 'sheet', 'str', 'scan_rows', 'int', 'return', 'list[ColumnDef]'))
             248 LOAD_CONST           (<Code311 code object read_headers at 0x106eecbf680, file matcher_core.py>, line 87)
             250 MAKE_FUNCTION        (default, annotation)
             252 STORE_NAME           (read_headers)

115:         254 LOAD_CONST           (('path', 'str', 'return', 'list[str]'))
             256 LOAD_CONST           (<Code311 code object list_sheets at 0x106eecbf790, file matcher_core.py>, line 115)
             258 MAKE_FUNCTION        (annotation)
             260 STORE_NAME           (list_sheets)

123:         262 LOAD_CONST           (('cfg', 'MatchConfig', 'return', 'tuple[dict[tuple[str, ...], list[Any]], int]'))
             264 LOAD_CONST           (<Code311 code object _build_b_index at 0x106eecbfbd0, file matcher_core.py>, line 123)
             266 MAKE_FUNCTION        (annotation)
             268 STORE_NAME           (_build_b_index)

147:         270 LOAD_CONST           ((20,))
             272 LOAD_CONST           (('cfg', 'MatchConfig', 'max_preview', 'int', 'return', 'dict'))
             274 LOAD_CONST           (<Code311 code object preview_match at 0x106eed80160, file matcher_core.py>, line 147)
             276 MAKE_FUNCTION        (default, annotation)
             278 STORE_NAME           (preview_match)

196:         280 PUSH_NULL
             282 LOAD_BUILD_CLASS
             284 LOAD_CONST           (<Code311 code object ValuePicker at 0x106eed80490, file matcher_core.py>, line 196)
             286 MAKE_FUNCTION        (No arguments)
             288 LOAD_CONST           ("ValuePicker")
             290 PRECALL              2
             294 CALL                 2
             304 STORE_NAME           (ValuePicker)

228:         306 LOAD_CONST           (('hits', 'list[Any]', 'cfg', 'MatchConfig', 'return', 'Any'))
             308 LOAD_CONST           (<Code311 code object _pick at 0x106eed805a0, file matcher_core.py>, line 228)
             310 MAKE_FUNCTION        (annotation)
             312 STORE_NAME           (_pick)

243:         314 LOAD_CONST           (('cfg', 'MatchConfig', 'out_path', 'str', 'return', 'MatchStats'))
             316 LOAD_CONST           (<Code311 code object execute_match at 0x106eed80af0, file matcher_core.py>, line 243)
             318 MAKE_FUNCTION        (annotation)
             320 STORE_NAME           (execute_match)
             322 LOAD_CONST           (None)
             324 RETURN_VALUE


# Method Name:       col_to_idx
# Filename:          matcher_core.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  1
# Stack size:        5
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        17
# Constants:
#    0: "'A' -> 1, 'AA' -> 27"
# Names:
#    0: column_index_from_string
#    1: str
#    2: strip
#    3: upper
# Varnames:
#	col
# Positional arguments:
#	col

 17:           0 RESUME               0

 19:           2 LOAD_GLOBAL          (NULL + column_index_from_string)
              14 LOAD_GLOBAL          (NULL + str)
              26 LOAD_FAST            (col)
              28 PRECALL              1
              32 CALL                 1
              42 LOAD_METHOD          (strip)
              64 PRECALL              0
              68 CALL                 0
              78 LOAD_METHOD          (upper)
             100 PRECALL              0
             104 CALL                 0
             114 PRECALL              1
             118 CALL                 1
             128 RETURN_VALUE


# Method Name:       idx_to_col
# Filename:          matcher_core.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  1
# Stack size:        3
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        22
# Constants:
#    0: None
# Names:
#    0: get_column_letter
# Varnames:
#	idx
# Positional arguments:
#	idx

 22:           0 RESUME               0

 23:           2 LOAD_GLOBAL          (NULL + get_column_letter)
              14 LOAD_FAST            (idx)
              16 PRECALL              1
              20 CALL                 1
              30 RETURN_VALUE


# Method Name:       normalize
# Filename:          matcher_core.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 2
# Number of locals:  4
# Stack size:        5
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        26
# Constants:
#    0: '把单元格值标准化为可比对的键字符串。'
#    1: None
#    2: ''
#    3: 'strftime'
#    4: '%Y-%m-%d %H:%M:%S'
# Names:
#    0: hasattr
#    1: strftime
#    2: Exception
#    3: str
#    4: isinstance
#    5: float
#    6: is_integer
#    7: int
#    8: strip
#    9: lower
# Varnames:
#	value, ignore_case, trim, v
# Positional arguments:
#	value
# Local variables:
#    1: ignore_case
#    2: trim
#    3: v

 26:           0 RESUME               0

 28:           2 LOAD_FAST            (value)
               4 POP_JUMP_FORWARD_IF_NOT_NONE (to 10)

 29:           6 LOAD_CONST           ("")
               8 RETURN_VALUE

 31:     >>   10 LOAD_FAST            (value)
              12 STORE_FAST           (v)

 32:          14 LOAD_GLOBAL          (NULL + hasattr)
              26 LOAD_FAST            (v)
              28 LOAD_CONST           ("strftime")
              30 PRECALL              2
              34 CALL                 2
              44 POP_JUMP_FORWARD_IF_FALSE (to 154)

 33:          46 NOP

 34:          48 LOAD_FAST            (v)
              50 LOAD_METHOD          (strftime)
              72 LOAD_CONST           ("%Y-%m-%d %H:%M:%S")
              74 PRECALL              1
              78 CALL                 1
              88 STORE_FAST           (v)
              90 JUMP_FORWARD         (to 324)
              92 PUSH_EXC_INFO

 35:          94 LOAD_GLOBAL          (Exception)
             106 CHECK_EXC_MATCH
             108 POP_JUMP_FORWARD_IF_FALSE (to 146)
             110 POP_TOP

 36:         112 LOAD_GLOBAL          (NULL + str)
             124 LOAD_FAST            (v)
             126 PRECALL              1
             130 CALL                 1
             140 STORE_FAST           (v)
             142 POP_EXCEPT
             144 JUMP_FORWARD         (to 324)

 35:     >>  146 RERAISE              0
             148 COPY                 3
             150 POP_EXCEPT
             152 RERAISE              1

 37:     >>  154 LOAD_GLOBAL          (NULL + isinstance)
             166 LOAD_FAST            (v)
             168 LOAD_GLOBAL          (float)
             180 PRECALL              2
             184 CALL                 2
             194 POP_JUMP_FORWARD_IF_FALSE (to 294)
             196 LOAD_FAST            (v)
             198 LOAD_METHOD          (is_integer)
             220 PRECALL              0
             224 CALL                 0
             234 POP_JUMP_FORWARD_IF_FALSE (to 294)

 39:         236 LOAD_GLOBAL          (NULL + str)
             248 LOAD_GLOBAL          (NULL + int)
             260 LOAD_FAST            (v)
             262 PRECALL              1
             266 CALL                 1
             276 PRECALL              1
             280 CALL                 1
             290 STORE_FAST           (v)
             292 JUMP_FORWARD         (to 324)

 41:     >>  294 LOAD_GLOBAL          (NULL + str)
             306 LOAD_FAST            (v)
             308 PRECALL              1
             312 CALL                 1
             322 STORE_FAST           (v)

 42:     >>  324 LOAD_FAST            (trim)
             326 POP_JUMP_FORWARD_IF_FALSE (to 368)

 43:         328 LOAD_FAST            (v)
             330 LOAD_METHOD          (strip)
             352 PRECALL              0
             356 CALL                 0
             366 STORE_FAST           (v)

 44:     >>  368 LOAD_FAST            (ignore_case)
             370 POP_JUMP_FORWARD_IF_FALSE (to 412)

 45:         372 LOAD_FAST            (v)
             374 LOAD_METHOD          (lower)
             396 PRECALL              0
             400 CALL                 0
             410 STORE_FAST           (v)

 46:     >>  412 LOAD_FAST            (v)
             414 RETURN_VALUE

ExceptionTable:
  48 to 88 -> 92 [0]
  92 to 140 -> 148 [1] lasti
  146 to 146 -> 148 [1] lasti

# Method Name:       MatchStats
# Filename:          matcher_core.py
# Argument count:    0
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  0
# Stack size:        3
# Flags:             0x01000000 (0x1000000)
# First Line:        49
# Constants:
#    0: 'MatchStats'
#    1: 0
#    2: 'int'
#    3: 'total_rows'
#    4: 'matched'
#    5: 'unmatched'
#    6: 'skipped_empty_key'
#    7: 'ambiguous'
#    8: 'filled'
#    9: None
# Names:
#    0: __name__
#    1: __module__
#    2: __qualname__
#    3: total_rows
#    4: __annotations__
#    5: matched
#    6: unmatched
#    7: skipped_empty_key
#    8: ambiguous
#    9: filled

 49:           0 RESUME               0
               2 LOAD_NAME            (__name__)
               4 STORE_NAME           (__module__)
               6 LOAD_CONST           ("MatchStats")
               8 STORE_NAME           (__qualname__)
              10 SETUP_ANNOTATIONS

 51:          12 LOAD_CONST           (0)
              14 STORE_NAME           (total_rows)
              16 LOAD_CONST           ("int")
              18 LOAD_NAME            (__annotations__)
              20 LOAD_CONST           ("total_rows")
              22 STORE_SUBSCR

 52:          26 LOAD_CONST           (0)
              28 STORE_NAME           (matched)
              30 LOAD_CONST           ("int")
              32 LOAD_NAME            (__annotations__)
              34 LOAD_CONST           ("matched")
              36 STORE_SUBSCR

 53:          40 LOAD_CONST           (0)
              42 STORE_NAME           (unmatched)
              44 LOAD_CONST           ("int")
              46 LOAD_NAME            (__annotations__)
              48 LOAD_CONST           ("unmatched")
              50 STORE_SUBSCR

 54:          54 LOAD_CONST           (0)
              56 STORE_NAME           (skipped_empty_key)
              58 LOAD_CONST           ("int")
              60 LOAD_NAME            (__annotations__)
              62 LOAD_CONST           ("skipped_empty_key")
              64 STORE_SUBSCR

 55:          68 LOAD_CONST           (0)
              70 STORE_NAME           (ambiguous)
              72 LOAD_CONST           ("int")
              74 LOAD_NAME            (__annotations__)
              76 LOAD_CONST           ("ambiguous")
              78 STORE_SUBSCR

 56:          82 LOAD_CONST           (0)
              84 STORE_NAME           (filled)
              86 LOAD_CONST           ("int")
              88 LOAD_NAME            (__annotations__)
              90 LOAD_CONST           ("filled")
              92 STORE_SUBSCR
              96 LOAD_CONST           (None)
              98 RETURN_VALUE


# Method Name:       ColumnDef
# Filename:          matcher_core.py
# Argument count:    0
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  0
# Stack size:        3
# Flags:             0x01000000 (0x1000000)
# First Line:        59
# Constants:
#    0: 'ColumnDef'
#    1: '一列：字母 + 表头（首行文本，可为空）'
#    2: 'str'
#    3: 'letter'
#    4: ''
#    5: 'header'
#    6: None
# Names:
#    0: __name__
#    1: __module__
#    2: __qualname__
#    3: __doc__
#    4: __annotations__
#    5: header

 59:           0 RESUME               0
               2 LOAD_NAME            (__name__)
               4 STORE_NAME           (__module__)
               6 LOAD_CONST           ("ColumnDef")
               8 STORE_NAME           (__qualname__)
              10 SETUP_ANNOTATIONS

 61:          12 LOAD_CONST           ("一列：字母 + 表头（首行文本，可为空）")
              14 STORE_NAME           (__doc__)

 62:          16 LOAD_CONST           ("str")
              18 LOAD_NAME            (__annotations__)
              20 LOAD_CONST           ("letter")
              22 STORE_SUBSCR

 63:          26 LOAD_CONST           ("")
              28 STORE_NAME           (header)
              30 LOAD_CONST           ("str")
              32 LOAD_NAME            (__annotations__)
              34 LOAD_CONST           ("header")
              36 STORE_SUBSCR
              40 LOAD_CONST           (None)
              42 RETURN_VALUE


# Method Name:       MatchConfig
# Filename:          matcher_core.py
# Argument count:    0
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  0
# Stack size:        3
# Flags:             0x01000000 (0x1000000)
# First Line:        66
# Constants:
#    0: 'MatchConfig'
#    1: 'str'
#    2: 'a_path'
#    3: 'b_path'
#    4: 'a_sheet'
#    5: 'b_sheet'
#    6: 'list[str]'
#    7: 'a_key_cols'
#    8: 'b_key_cols'
#    9: 'b_value_col'
#   10: 'a_target_col'
#   11: 1
#   12: 'int'
#   13: 'a_header_rows'
#   14: 'b_header_rows'
#   15: 'sequential'
#   16: 'duplicate_policy'
#   17: ' / '
#   18: 'join_sep'
#   19: True
#   20: 'bool'
#   21: 'ignore_case'
#   22: 'trim'
#   23: 'overwrite_target'
#   24: 0
#   25: 'max_rows'
#   26: None
# Names:
#    0: __name__
#    1: __module__
#    2: __qualname__
#    3: __annotations__
#    4: a_header_rows
#    5: b_header_rows
#    6: duplicate_policy
#    7: join_sep
#    8: ignore_case
#    9: trim
#   10: overwrite_target
#   11: max_rows

 66:           0 RESUME               0
               2 LOAD_NAME            (__name__)
               4 STORE_NAME           (__module__)
               6 LOAD_CONST           ("MatchConfig")
               8 STORE_NAME           (__qualname__)
              10 SETUP_ANNOTATIONS

 68:          12 LOAD_CONST           ("str")
              14 LOAD_NAME            (__annotations__)
              16 LOAD_CONST           ("a_path")
              18 STORE_SUBSCR

 69:          22 LOAD_CONST           ("str")
              24 LOAD_NAME            (__annotations__)
              26 LOAD_CONST           ("b_path")
              28 STORE_SUBSCR

 70:          32 LOAD_CONST           ("str")
              34 LOAD_NAME            (__annotations__)
              36 LOAD_CONST           ("a_sheet")
              38 STORE_SUBSCR

 71:          42 LOAD_CONST           ("str")
              44 LOAD_NAME            (__annotations__)
              46 LOAD_CONST           ("b_sheet")
              48 STORE_SUBSCR

 72:          52 LOAD_CONST           ("list[str]")
              54 LOAD_NAME            (__annotations__)
              56 LOAD_CONST           ("a_key_cols")
              58 STORE_SUBSCR

 73:          62 LOAD_CONST           ("list[str]")
              64 LOAD_NAME            (__annotations__)
              66 LOAD_CONST           ("b_key_cols")
              68 STORE_SUBSCR

 74:          72 LOAD_CONST           ("str")
              74 LOAD_NAME            (__annotations__)
              76 LOAD_CONST           ("b_value_col")
              78 STORE_SUBSCR

 75:          82 LOAD_CONST           ("str")
              84 LOAD_NAME            (__annotations__)
              86 LOAD_CONST           ("a_target_col")
              88 STORE_SUBSCR

 76:          92 LOAD_CONST           (1)
              94 STORE_NAME           (a_header_rows)
              96 LOAD_CONST           ("int")
              98 LOAD_NAME            (__annotations__)
             100 LOAD_CONST           ("a_header_rows")
             102 STORE_SUBSCR

 77:         106 LOAD_CONST           (1)
             108 STORE_NAME           (b_header_rows)
             110 LOAD_CONST           ("int")
             112 LOAD_NAME            (__annotations__)
             114 LOAD_CONST           ("b_header_rows")
             116 STORE_SUBSCR

 78:         120 LOAD_CONST           ("sequential")
             122 STORE_NAME           (duplicate_policy)
             124 LOAD_CONST           ("str")
             126 LOAD_NAME            (__annotations__)
             128 LOAD_CONST           ("duplicate_policy")
             130 STORE_SUBSCR

 79:         134 LOAD_CONST           (" / ")
             136 STORE_NAME           (join_sep)
             138 LOAD_CONST           ("str")
             140 LOAD_NAME            (__annotations__)
             142 LOAD_CONST           ("join_sep")
             144 STORE_SUBSCR

 80:         148 LOAD_CONST           (True)
             150 STORE_NAME           (ignore_case)
             152 LOAD_CONST           ("bool")
             154 LOAD_NAME            (__annotations__)
             156 LOAD_CONST           ("ignore_case")
             158 STORE_SUBSCR

 81:         162 LOAD_CONST           (True)
             164 STORE_NAME           (trim)
             166 LOAD_CONST           ("bool")
             168 LOAD_NAME            (__annotations__)
             170 LOAD_CONST           ("trim")
             172 STORE_SUBSCR

 82:         176 LOAD_CONST           (True)
             178 STORE_NAME           (overwrite_target)
             180 LOAD_CONST           ("bool")
             182 LOAD_NAME            (__annotations__)
             184 LOAD_CONST           ("overwrite_target")
             186 STORE_SUBSCR

 84:         190 LOAD_CONST           (0)
             192 STORE_NAME           (max_rows)
             194 LOAD_CONST           ("int")
             196 LOAD_NAME            (__annotations__)
             198 LOAD_CONST           ("max_rows")
             200 STORE_SUBSCR
             204 LOAD_CONST           (None)
             206 RETURN_VALUE


# Method Name:       read_headers
# Filename:          matcher_core.py
# Argument count:    3
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  15
# Stack size:        8
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        87
# Constants:
#    0: '读取一个 sheet 前 scan_rows 行，推断每列的表头文本与总列数。'
#    1: True
#    2: ('read_only', 'data_only')
#    3: 0
#    4: 1
#    5: ('min_row', 'max_row', 'values_only')
#    6: ('start',)
#    7: None
#    8: ''
#    9: ('letter', 'header')
# Names:
#    0: load_workbook
#    1: sheetnames
#    2: enumerate
#    3: iter_rows
#    4: append
#    5: max
#    6: len
#    7: range
#    8: str
#    9: strip
#   10: ColumnDef
#   11: idx_to_col
#   12: close
# Varnames:
#	path, sheet, scan_rows, wb, ws, rows, i, row, max_col, r, headers, c, texts, v, header
# Positional arguments:
#	path, sheet, scan_rows
# Local variables:
#    3: wb
#    4: ws
#    5: rows
#    6: i
#    7: row
#    8: max_col
#    9: r
#   10: headers
#   11: c
#   12: texts
#   13: v
#   14: header

 87:           0 RESUME               0

 89:           2 LOAD_GLOBAL          (NULL + load_workbook)
              14 LOAD_FAST            (path)
              16 LOAD_CONST           (True)
              18 LOAD_CONST           (True)
              20 KW_NAMES             (('read_only', 'data_only'))
              22 PRECALL              3
              26 CALL                 3
              36 STORE_FAST           (wb)

 90:          38 NOP

 91:          40 LOAD_FAST            (sheet)
              42 LOAD_FAST            (wb)
              44 LOAD_ATTR            (sheetnames)
              54 CONTAINS_OP          (in)
              56 POP_JUMP_FORWARD_IF_FALSE (to 74)
              58 LOAD_FAST            (wb)
              60 LOAD_FAST            (sheet)
              62 BINARY_SUBSCR
              72 JUMP_FORWARD         (to 110)
         >>   74 LOAD_FAST            (wb)
              76 LOAD_FAST            (wb)
              78 LOAD_ATTR            (sheetnames)
              88 LOAD_CONST           (0)
              90 BINARY_SUBSCR
             100 BINARY_SUBSCR
         >>  110 STORE_FAST           (ws)

 92:         112 BUILD_LIST           0
             114 STORE_FAST           (rows)

 93:         116 LOAD_GLOBAL          (NULL + enumerate)
             128 LOAD_FAST            (ws)
             130 LOAD_METHOD          (iter_rows)
             152 LOAD_CONST           (1)
             154 LOAD_FAST            (scan_rows)
             156 LOAD_CONST           (True)
             158 KW_NAMES             (('min_row', 'max_row', 'values_only'))
             160 PRECALL              3
             164 CALL                 3
             174 LOAD_CONST           (1)
             176 KW_NAMES             (('start',))
             178 PRECALL              2
             182 CALL                 2
             192 GET_ITER
             194 FOR_ITER             (to 248)
             196 UNPACK_SEQUENCE      2
             200 STORE_FAST           (i)
             202 STORE_FAST           (row)

 94:         204 LOAD_FAST            (rows)
             206 LOAD_METHOD          (append)
             228 LOAD_FAST            (row)
             230 PRECALL              1
             234 CALL                 1
             244 POP_TOP
             246 JUMP_BACKWARD        (to 194)

 95:     >>  248 LOAD_CONST           (0)
             250 STORE_FAST           (max_col)

 96:         252 LOAD_FAST            (rows)
             254 GET_ITER
             256 FOR_ITER             (to 320)
             258 STORE_FAST           (r)

 97:         260 LOAD_GLOBAL          (NULL + max)
             272 LOAD_FAST            (max_col)
             274 LOAD_GLOBAL          (NULL + len)
             286 LOAD_FAST            (r)
             288 PRECALL              1
             292 CALL                 1
         >>  302 PRECALL              2
             306 CALL                 2
             316 STORE_FAST           (max_col)
             318 JUMP_BACKWARD        (to 256)

 98:     >>  320 LOAD_FAST            (max_col)
             322 LOAD_CONST           (0)
             324 COMPARE_OP           (==)
             330 POP_JUMP_FORWARD_IF_FALSE (to 336)

 99:         332 LOAD_CONST           (1)
             334 STORE_FAST           (max_col)

100:     >>  336 BUILD_LIST           0
             338 STORE_FAST           (headers)

101:         340 LOAD_GLOBAL          (NULL + range)
             352 LOAD_CONST           (1)
             354 LOAD_FAST            (max_col)
             356 LOAD_CONST           (1)
             358 BINARY_OP            (+)
             362 PRECALL              2
             366 CALL                 2
             376 GET_ITER
             378 FOR_ITER             (to 764)
             380 STORE_FAST           (c)

102:         382 BUILD_LIST           0
         >>  384 STORE_FAST           (texts)

103:         386 LOAD_FAST            (rows)
             388 GET_ITER
             390 FOR_ITER             (to 640)
             392 STORE_FAST           (r)

104:         394 LOAD_FAST            (c)
             396 LOAD_CONST           (1)
             398 BINARY_OP            (-)
             402 LOAD_GLOBAL          (NULL + len)
             414 LOAD_FAST            (r)
             416 PRECALL              1
             420 CALL                 1
             430 COMPARE_OP           (<)
             436 POP_JUMP_FORWARD_IF_FALSE (to 460)
             438 LOAD_FAST            (r)
             440 LOAD_FAST            (c)
             442 LOAD_CONST           (1)
             444 BINARY_OP            (-)
             448 BINARY_SUBSCR
             458 JUMP_FORWARD         (to 462)
         >>  460 LOAD_CONST           (None)
         >>  462 STORE_FAST           (v)

105:         464 LOAD_FAST            (v)
             466 POP_JUMP_FORWARD_IF_NONE (to 638)
             468 LOAD_GLOBAL          (NULL + str)
             480 LOAD_FAST            (v)
             482 PRECALL              1
             486 CALL                 1
             496 LOAD_METHOD          (strip)
             518 PRECALL              0
             522 CALL                 0
             532 POP_JUMP_FORWARD_IF_FALSE (to 638)

106:         534 LOAD_FAST            (texts)
             536 LOAD_METHOD          (append)
             558 LOAD_GLOBAL          (NULL + str)
             570 LOAD_FAST            (v)
             572 PRECALL              1
             576 CALL                 1
             586 LOAD_METHOD          (strip)
             608 PRECALL              0
             612 CALL                 0
             622 PRECALL              1
             626 CALL                 1
             636 POP_TOP
         >>  638 JUMP_BACKWARD        (to 390)

108:     >>  640 LOAD_FAST            (texts)
             642 POP_JUMP_FORWARD_IF_FALSE (to 660)
             644 LOAD_FAST            (texts)
             646 LOAD_CONST           (0)
             648 BINARY_SUBSCR
             658 JUMP_FORWARD         (to 662)
         >>  660 LOAD_CONST           ("")
         >>  662 STORE_FAST           (header)

109:         664 LOAD_FAST            (headers)
             666 LOAD_METHOD          (append)
             688 LOAD_GLOBAL          (NULL + ColumnDef)
             700 LOAD_GLOBAL          (NULL + idx_to_col)
             712 LOAD_FAST            (c)
             714 PRECALL              1
             718 CALL                 1
             728 LOAD_FAST            (header)
             730 KW_NAMES             (('letter', 'header'))
             732 PRECALL              2
             736 CALL                 2
             746 PRECALL              1
             750 CALL                 1
             760 POP_TOP
             762 JUMP_BACKWARD        (to 378)

110:     >>  764 LOAD_FAST            (headers)

112:         766 LOAD_FAST            (wb)
             768 LOAD_METHOD          (close)
             790 PRECALL              0
             794 CALL                 0
             804 POP_TOP
             806 RETURN_VALUE
             808 PUSH_EXC_INFO
             810 LOAD_FAST            (wb)
             812 LOAD_METHOD          (close)
             834 PRECALL              0
             838 CALL                 0
             848 POP_TOP
             850 RERAISE              0
             852 COPY                 3
             854 POP_EXCEPT
             856 RERAISE              1

ExceptionTable:
  40 to 764 -> 808 [0]
  808 to 850 -> 852 [1] lasti

# Method Name:       list_sheets
# Filename:          matcher_core.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  2
# Stack size:        5
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        115
# Constants:
#    0: None
#    1: True
#    2: ('read_only', 'data_only')
# Names:
#    0: load_workbook
#    1: list
#    2: sheetnames
#    3: close
# Varnames:
#	path, wb
# Positional arguments:
#	path
# Local variables:
#    1: wb

115:           0 RESUME               0

116:           2 LOAD_GLOBAL          (NULL + load_workbook)
              14 LOAD_FAST            (path)
              16 LOAD_CONST           (True)
              18 LOAD_CONST           (True)
              20 KW_NAMES             (('read_only', 'data_only'))
              22 PRECALL              3
              26 CALL                 3
              36 STORE_FAST           (wb)

117:          38 NOP

118:          40 LOAD_GLOBAL          (NULL + list)
              52 LOAD_FAST            (wb)
              54 LOAD_ATTR            (sheetnames)
              64 PRECALL              1
              68 CALL                 1

120:          78 LOAD_FAST            (wb)
              80 LOAD_METHOD          (close)
             102 PRECALL              0
             106 CALL                 0
             116 POP_TOP
             118 RETURN_VALUE
             120 PUSH_EXC_INFO
             122 LOAD_FAST            (wb)
             124 LOAD_METHOD          (close)
             146 PRECALL              0
             150 CALL                 0
             160 POP_TOP
             162 RERAISE              0
             164 COPY                 3
             166 POP_EXCEPT
             168 RERAISE              1

ExceptionTable:
  40 to 76 -> 120 [0]
  120 to 162 -> 164 [1] lasti

# Method Name:       _build_b_index
# Filename:          matcher_core.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  10
# Stack size:        5
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        123
# Constants:
#    0: '扫描 B 表，构建 键元组 -> [取值...] 的索引。返回 (索引, B 表数据行数)。'
#    1: True
#    2: ('read_only', 'data_only')
#    3: 0
#    4: <Code311 code object <listcomp> at 0x106eecbf8a0, file matcher_core.py>, line 128
#    5: 1
#    6: ('min_row', 'values_only')
#    7: 'idx'
#    8: 'int'
#    9: 'return'
#   10: 'Any'
#   11: <Code311 code object cellv at 0x106eecbf9b0, file matcher_core.py>, line 135
#   12: <Code311 code object <genexpr> at 0x106eecbfac0, file matcher_core.py>, line 137
#   13: None
#   14: ('idx', 'int', 'return', 'Any')
# Names:
#    0: load_workbook
#    1: b_path
#    2: b_sheet
#    3: sheetnames
#    4: b_key_cols
#    5: col_to_idx
#    6: b_value_col
#    7: max
#    8: iter_rows
#    9: b_header_rows
#   10: tuple
#   11: any
#   12: setdefault
#   13: append
#   14: close
# Varnames:
#	cfg, wb, ws, b_key_idx, b_val_idx, need, index, row_count, key, val
# Positional arguments:
#	cfg
# Local variables:
#    1: wb
#    2: ws
#    3: b_key_idx
#    4: b_val_idx
#    5: need
#    6: index
#    7: row_count
#    8: key
#    9: val
# Cell variables:
#    0: cfg
#    1: cellv
#    2: row
               0 MAKE_CELL            (cfg)
               2 MAKE_CELL            (cellv)
               4 MAKE_CELL            (row)

123:           6 RESUME               0

125:           8 LOAD_GLOBAL          (NULL + load_workbook)
              20 LOAD_DEREF           (cfg)
              22 LOAD_ATTR            (b_path)
              32 LOAD_CONST           (True)
              34 LOAD_CONST           (True)
              36 KW_NAMES             (('read_only', 'data_only'))
              38 PRECALL              3
              42 CALL                 3
              52 STORE_FAST           (wb)

126:          54 NOP

127:          56 LOAD_DEREF           (cfg)
              58 LOAD_ATTR            (b_sheet)
              68 LOAD_FAST            (wb)
              70 LOAD_ATTR            (sheetnames)
              80 CONTAINS_OP          (in)
              82 POP_JUMP_FORWARD_IF_FALSE (to 110)
              84 LOAD_FAST            (wb)
              86 LOAD_DEREF           (cfg)
              88 LOAD_ATTR            (b_sheet)
              98 BINARY_SUBSCR
             108 JUMP_FORWARD         (to 146)
         >>  110 LOAD_FAST            (wb)
             112 LOAD_FAST            (wb)
             114 LOAD_ATTR            (sheetnames)
             124 LOAD_CONST           (0)
             126 BINARY_SUBSCR
             136 BINARY_SUBSCR
         >>  146 STORE_FAST           (ws)

128:         148 LOAD_CONST           (<Code311 code object <listcomp> at 0x106eecbf8a0, file matcher_core.py>, line 128)
             150 MAKE_FUNCTION        (No arguments)
             152 LOAD_DEREF           (cfg)
             154 LOAD_ATTR            (b_key_cols)
             164 GET_ITER
             166 PRECALL              0
             170 CALL                 0
             180 STORE_FAST           (b_key_idx)

129:         182 LOAD_GLOBAL          (NULL + col_to_idx)
             194 LOAD_DEREF           (cfg)
             196 LOAD_ATTR            (b_value_col)
             206 PRECALL              1
             210 CALL                 1
             220 STORE_FAST           (b_val_idx)

130:         222 LOAD_GLOBAL          (NULL + max)
             234 LOAD_FAST            (b_key_idx)
             236 LOAD_FAST            (b_val_idx)
             238 BUILD_LIST           1
             240 BINARY_OP            (+)
             244 PRECALL              1
             248 CALL                 1
             258 STORE_FAST           (need)

131:         260 BUILD_MAP            0
             262 STORE_FAST           (index)

132:         264 LOAD_CONST           (0)
             266 STORE_FAST           (row_count)

133:         268 LOAD_FAST            (ws)
             270 LOAD_METHOD          (iter_rows)
             292 LOAD_DEREF           (cfg)
             294 LOAD_ATTR            (b_header_rows)
             304 LOAD_CONST           (1)
             306 BINARY_OP            (+)
             310 LOAD_CONST           (True)
             312 KW_NAMES             (('min_row', 'values_only'))
             314 PRECALL              2
             318 CALL                 2
             328 GET_ITER
             330 FOR_ITER             (to 550)
             332 STORE_DEREF          (row)

134:         334 LOAD_FAST            (row_count)
             336 LOAD_CONST           (1)
             338 BINARY_OP            (+=)
             342 STORE_FAST           (row_count)

135:         344 LOAD_CONST           (('idx', 'int', 'return', 'Any'))
             346 LOAD_CLOSURE         (row)
             348 BUILD_TUPLE          1
             350 LOAD_CONST           (<Code311 code object cellv at 0x106eecbf9b0, file matcher_core.py>, line 135)
             352 MAKE_FUNCTION        (annotation, closure)
             354 STORE_DEREF          (cellv)

137:         356 LOAD_GLOBAL          (NULL + tuple)
             368 LOAD_CLOSURE         (cellv)
             370 LOAD_CLOSURE         (cfg)
             372 BUILD_TUPLE          2
             374 LOAD_CONST           (<Code311 code object <genexpr> at 0x106eecbfac0, file matcher_core.py>, line 137)
             376 MAKE_FUNCTION        (closure)
             378 LOAD_FAST            (b_key_idx)
             380 GET_ITER
             382 PRECALL              0
             386 CALL                 0
             396 PRECALL              1
             400 CALL                 1
             410 STORE_FAST           (key)

138:         412 LOAD_GLOBAL          (NULL + any)
             424 LOAD_FAST            (key)
             426 PRECALL              1
             430 CALL                 1
             440 POP_JUMP_FORWARD_IF_TRUE (to 444)

139:         442 JUMP_BACKWARD        (to 330)

140:     >>  444 PUSH_NULL
             446 LOAD_DEREF           (cellv)
             448 LOAD_FAST            (b_val_idx)
             450 PRECALL              1
             454 CALL                 1
             464 STORE_FAST           (val)

141:         466 LOAD_FAST            (index)
             468 LOAD_METHOD          (setdefault)
             490 LOAD_FAST            (key)
             492 BUILD_LIST           0
             494 PRECALL              2
             498 CALL                 2
             508 LOAD_METHOD          (append)
             530 LOAD_FAST            (val)
             532 PRECALL              1
             536 CALL                 1
             546 POP_TOP
             548 JUMP_BACKWARD        (to 330)

142:     >>  550 LOAD_FAST            (index)
             552 LOAD_FAST            (row_count)
             554 BUILD_TUPLE          2

144:         556 LOAD_FAST            (wb)
         >>  558 LOAD_METHOD          (close)
             580 PRECALL              0
             584 CALL                 0
             594 POP_TOP
             596 RETURN_VALUE
             598 PUSH_EXC_INFO
             600 LOAD_FAST            (wb)
             602 LOAD_METHOD          (close)
             624 PRECALL              0
             628 CALL                 0
             638 POP_TOP
             640 RERAISE              0
             642 COPY                 3
             644 POP_EXCEPT
             646 RERAISE              1

ExceptionTable:
  56 to 554 -> 598 [0]
  598 to 640 -> 642 [1] lasti

# Method Name:       preview_match
# Filename:          matcher_core.py
# Argument count:    2
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  15
# Stack size:        7
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        147
# Constants:
#    0: '只计算不落盘，返回统计与预览行，供界面预览。'
#    1: <Code311 code object <listcomp> at 0x106eecbfce0, file matcher_core.py>, line 150
#    2: True
#    3: ('read_only', 'data_only')
#    4: 0
#    5: 1
#    6: ('min_row', 'values_only')
#    7: ('start',)
#    8: 'idx'
#    9: 'int'
#   10: 'return'
#   11: 'Any'
#   12: <Code311 code object cellv at 0x106eecbfdf0, file matcher_core.py>, line 162
#   13: <Code311 code object <genexpr> at 0x106eecbff00, file matcher_core.py>, line 164
#   14: ''
#   15: <Code311 code object <listcomp> at 0x106eed80050, file matcher_core.py>, line 183
#   16: ('row', 'keys', 'result')
#   17: ('stats', 'b_rows', 'index_size', 'previews')
#   18: ('idx', 'int', 'return', 'Any')
# Names:
#    0: _build_b_index
#    1: a_key_cols
#    2: MatchStats
#    3: ValuePicker
#    4: load_workbook
#    5: a_path
#    6: a_sheet
#    7: sheetnames
#    8: max
#    9: enumerate
#   10: iter_rows
#   11: a_header_rows
#   12: total_rows
#   13: max_rows
#   14: tuple
#   15: any
#   16: skipped_empty_key
#   17: get
#   18: unmatched
#   19: matched
#   20: len
#   21: ambiguous
#   22: pick
#   23: filled
#   24: append
#   25: close
# Varnames:
#	cfg, max_preview, index, b_rows, a_key_idx, stats, picker, previews, wb, ws, need, r, key, result, hits
# Positional arguments:
#	cfg, max_preview
# Local variables:
#    2: index
#    3: b_rows
#    4: a_key_idx
#    5: stats
#    6: picker
#    7: previews
#    8: wb
#    9: ws
#   10: need
#   11: r
#   12: key
#   13: result
#   14: hits
# Cell variables:
#    0: cfg
#    1: cellv
#    2: row
               0 MAKE_CELL            (cfg)
               2 MAKE_CELL            (cellv)
               4 MAKE_CELL            (row)

147:           6 RESUME               0

149:           8 LOAD_GLOBAL          (NULL + _build_b_index)
              20 LOAD_DEREF           (cfg)
              22 PRECALL              1
              26 CALL                 1
              36 UNPACK_SEQUENCE      2
              40 STORE_FAST           (index)
              42 STORE_FAST           (b_rows)

150:          44 LOAD_CONST           (<Code311 code object <listcomp> at 0x106eecbfce0, file matcher_core.py>, line 150)
              46 MAKE_FUNCTION        (No arguments)
              48 LOAD_DEREF           (cfg)
              50 LOAD_ATTR            (a_key_cols)
              60 GET_ITER
              62 PRECALL              0
              66 CALL                 0
              76 STORE_FAST           (a_key_idx)

151:          78 LOAD_GLOBAL          (NULL + MatchStats)
              90 PRECALL              0
              94 CALL                 0
             104 STORE_FAST           (stats)

152:         106 LOAD_GLOBAL          (NULL + ValuePicker)
             118 LOAD_DEREF           (cfg)
             120 PRECALL              1
             124 CALL                 1
             134 STORE_FAST           (picker)

153:         136 BUILD_LIST           0
             138 STORE_FAST           (previews)

154:         140 LOAD_GLOBAL          (NULL + load_workbook)
             152 LOAD_DEREF           (cfg)
             154 LOAD_ATTR            (a_path)
             164 LOAD_CONST           (True)
             166 LOAD_CONST           (True)
             168 KW_NAMES             (('read_only', 'data_only'))
             170 PRECALL              3
             174 CALL                 3
             184 STORE_FAST           (wb)

155:         186 NOP

156:         188 LOAD_DEREF           (cfg)
             190 LOAD_ATTR            (a_sheet)
             200 LOAD_FAST            (wb)
             202 LOAD_ATTR            (sheetnames)
             212 CONTAINS_OP          (in)
             214 POP_JUMP_FORWARD_IF_FALSE (to 242)
             216 LOAD_FAST            (wb)
             218 LOAD_DEREF           (cfg)
             220 LOAD_ATTR            (a_sheet)
             230 BINARY_SUBSCR
             240 JUMP_FORWARD         (to 278)
         >>  242 LOAD_FAST            (wb)
             244 LOAD_FAST            (wb)
             246 LOAD_ATTR            (sheetnames)
             256 LOAD_CONST           (0)
             258 BINARY_SUBSCR
             268 BINARY_SUBSCR
         >>  278 STORE_FAST           (ws)

157:         280 LOAD_GLOBAL          (NULL + max)
             292 LOAD_FAST            (a_key_idx)
             294 PRECALL              1
             298 CALL                 1
             308 STORE_FAST           (need)

158:         310 LOAD_GLOBAL          (NULL + enumerate)
             322 LOAD_FAST            (ws)
             324 LOAD_METHOD          (iter_rows)
             346 LOAD_DEREF           (cfg)
             348 LOAD_ATTR            (a_header_rows)
             358 LOAD_CONST           (1)
             360 BINARY_OP            (+)
             364 LOAD_CONST           (True)
             366 KW_NAMES             (('min_row', 'values_only'))
             368 PRECALL              2
             372 CALL                 2
             382 LOAD_DEREF           (cfg)
             384 LOAD_ATTR            (a_header_rows)
             394 LOAD_CONST           (1)
             396 BINARY_OP            (+)
             400 KW_NAMES             (('start',))
             402 PRECALL              2
             406 CALL                 2
             416 GET_ITER
             418 EXTENDED_ARG         (256)
             420 FOR_ITER             (to 1042)
             422 UNPACK_SEQUENCE      2
             426 STORE_FAST           (r)
             428 STORE_DEREF          (row)

159:         430 LOAD_FAST            (stats)
             432 COPY                 1
             434 LOAD_ATTR            (total_rows)
             444 LOAD_CONST           (1)
             446 BINARY_OP            (+=)
             450 SWAP                 (TOS <-> TOS1)
             452 STORE_ATTR           (total_rows)

160:         462 LOAD_DEREF           (cfg)
             464 LOAD_ATTR            (max_rows)
             474 POP_JUMP_FORWARD_IF_FALSE (to 514)
             476 LOAD_FAST            (stats)
             478 LOAD_ATTR            (total_rows)
             488 LOAD_DEREF           (cfg)
             490 LOAD_ATTR            (max_rows)
             500 COMPARE_OP           (>)
             506 POP_JUMP_FORWARD_IF_FALSE (to 514)

161:         508 POP_TOP
             510 EXTENDED_ARG         (256)
             512 JUMP_FORWARD         (to 1042)

162:     >>  514 LOAD_CONST           (('idx', 'int', 'return', 'Any'))
             516 LOAD_CLOSURE         (row)
             518 BUILD_TUPLE          1
             520 LOAD_CONST           (<Code311 code object cellv at 0x106eecbfdf0, file matcher_core.py>, line 162)
             522 MAKE_FUNCTION        (annotation, closure)
             524 STORE_DEREF          (cellv)

164:         526 LOAD_GLOBAL          (NULL + tuple)
             538 LOAD_CLOSURE         (cellv)
             540 LOAD_CLOSURE         (cfg)
             542 BUILD_TUPLE          2
             544 LOAD_CONST           (<Code311 code object <genexpr> at 0x106eecbff00, file matcher_core.py>, line 164)
             546 MAKE_FUNCTION        (closure)
             548 LOAD_FAST            (a_key_idx)
             550 GET_ITER
             552 PRECALL              0
             556 CALL                 0
             566 PRECALL              1
             570 CALL                 1
             580 STORE_FAST           (key)

165:         582 LOAD_GLOBAL          (NULL + any)
             594 LOAD_FAST            (key)
             596 PRECALL              1
             600 CALL                 1
             610 POP_JUMP_FORWARD_IF_TRUE (to 650)

166:         612 LOAD_FAST            (stats)
             614 COPY                 1
             616 LOAD_ATTR            (skipped_empty_key)
             626 LOAD_CONST           (1)
             628 BINARY_OP            (+=)
             632 SWAP                 (TOS <-> TOS1)
             634 STORE_ATTR           (skipped_empty_key)

167:         644 LOAD_CONST           ("")
             646 STORE_FAST           (result)
             648 JUMP_FORWARD         (to 882)

169:     >>  650 LOAD_FAST            (index)
             652 LOAD_METHOD          (get)
             674 LOAD_FAST            (key)
             676 BUILD_LIST           0
             678 PRECALL              2
             682 CALL                 2
             692 STORE_FAST           (hits)

170:         694 LOAD_FAST            (hits)
             696 POP_JUMP_FORWARD_IF_TRUE (to 736)

171:         698 LOAD_FAST            (stats)
             700 COPY                 1
             702 LOAD_ATTR            (unmatched)
             712 LOAD_CONST           (1)
             714 BINARY_OP            (+=)
             718 SWAP                 (TOS <-> TOS1)
             720 STORE_ATTR           (unmatched)

172:         730 LOAD_CONST           ("")
             732 STORE_FAST           (result)
             734 JUMP_FORWARD         (to 882)

174:     >>  736 LOAD_FAST            (stats)
             738 COPY                 1
             740 LOAD_ATTR            (matched)
             750 LOAD_CONST           (1)
             752 BINARY_OP            (+=)
             756 SWAP                 (TOS <-> TOS1)
             758 STORE_ATTR           (matched)

175:         768 LOAD_GLOBAL          (NULL + len)
             780 LOAD_FAST            (hits)
             782 PRECALL              1
             786 CALL                 1
             796 LOAD_CONST           (1)
             798 COMPARE_OP           (>)
             804 POP_JUMP_FORWARD_IF_FALSE (to 838)

176:         806 LOAD_FAST            (stats)
             808 COPY                 1
             810 LOAD_ATTR            (ambiguous)
             820 LOAD_CONST           (1)
             822 BINARY_OP            (+=)
             826 SWAP                 (TOS <-> TOS1)
             828 STORE_ATTR           (ambiguous)

177:     >>  838 LOAD_FAST            (picker)
             840 LOAD_METHOD          (pick)
             862 LOAD_FAST            (key)
             864 LOAD_FAST            (hits)
             866 PRECALL              2
             870 CALL                 2
             880 STORE_FAST           (result)

178:     >>  882 LOAD_FAST            (result)
             884 LOAD_CONST           ("")
             886 COMPARE_OP           (!=)
             892 POP_JUMP_FORWARD_IF_FALSE (to 926)

179:         894 LOAD_FAST            (stats)
             896 COPY                 1
             898 LOAD_ATTR            (filled)
             908 LOAD_CONST           (1)
             910 BINARY_OP            (+=)
             914 SWAP                 (TOS <-> TOS1)
             916 STORE_ATTR           (filled)

180:     >>  926 LOAD_GLOBAL          (NULL + len)
             938 LOAD_FAST            (previews)
             940 PRECALL              1
             944 CALL                 1
             954 LOAD_FAST            (max_preview)
             956 COMPARE_OP           (<)
             962 POP_JUMP_FORWARD_IF_FALSE (to 1038)

181:         964 LOAD_FAST            (previews)
             966 LOAD_METHOD          (append)

182:         988 LOAD_FAST            (r)

183:         990 LOAD_CLOSURE         (cellv)
             992 BUILD_TUPLE          1
             994 LOAD_CONST           (<Code311 code object <listcomp> at 0x106eed80050, file matcher_core.py>, line 183)
             996 MAKE_FUNCTION        (closure)
             998 LOAD_FAST            (a_key_idx)
            1000 GET_ITER
            1002 PRECALL              0
            1006 CALL                 0

184:        1016 LOAD_FAST            (result)

181:        1018 LOAD_CONST           (('row', 'keys', 'result'))
            1020 BUILD_CONST_KEY_MAP  3
            1022 PRECALL              1
            1026 CALL                 1
            1036 POP_TOP
         >> 1038 EXTENDED_ARG         (256)
            1040 JUMP_BACKWARD        (to 418)

187:     >> 1042 LOAD_FAST            (wb)
            1044 LOAD_METHOD          (close)
            1066 PRECALL              0
            1070 CALL                 0
            1080 POP_TOP
            1082 JUMP_FORWARD         (to 1134)
            1084 PUSH_EXC_INFO
            1086 LOAD_FAST            (wb)
            1088 LOAD_METHOD          (close)
            1110 PRECALL              0
            1114 CALL                 0
            1124 POP_TOP
            1126 RERAISE              0
            1128 COPY                 3
            1130 POP_EXCEPT
            1132 RERAISE              1

189:     >> 1134 LOAD_FAST            (stats)

190:        1136 LOAD_FAST            (b_rows)

191:        1138 LOAD_GLOBAL          (NULL + len)
            1150 LOAD_FAST            (index)
            1152 PRECALL              1
            1156 CALL                 1

192:        1166 LOAD_FAST            (previews)

188:        1168 LOAD_CONST           (('stats', 'b_rows', 'index_size', 'previews'))
            1170 BUILD_CONST_KEY_MAP  4
            1172 RETURN_VALUE

ExceptionTable:
  188 to 1040 -> 1084 [0]
  1084 to 1126 -> 1128 [1] lasti

# Method Name:       ValuePicker
# Filename:          matcher_core.py
# Argument count:    0
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  0
# Stack size:        2
# Flags:             0x01000000 (0x1000000)
# First Line:        196
# Constants:
#    0: 'ValuePicker'
#    1: '按策略从某个键的候选值列表中取值。\n\n    - sequential: 按出现顺序逐个分配，实现「行与行对应」（同一键第 N 次出现取第 N 个值）\n    - first: 永远取第一条\n    - join: 把多条去重后用分隔符拼接\n    '
#    2: 'cfg'
#    3: 'MatchConfig'
#    4: <Code311 code object __init__ at 0x106eed80270, file matcher_core.py>, line 203
#    5: 'key'
#    6: 'tuple[str, ...]'
#    7: 'hits'
#    8: 'list[Any]'
#    9: 'return'
#   10: 'Any'
#   11: <Code311 code object pick at 0x106eed80380, file matcher_core.py>, line 207
#   12: None
#   13: ('cfg', 'MatchConfig')
#   14: ('key', 'tuple[str, ...]', 'hits', 'list[Any]', 'return', 'Any')
# Names:
#    0: __name__
#    1: __module__
#    2: __qualname__
#    3: __doc__
#    4: __init__
#    5: pick

196:           0 RESUME               0
               2 LOAD_NAME            (__name__)
               4 STORE_NAME           (__module__)
               6 LOAD_CONST           ("ValuePicker")
               8 STORE_NAME           (__qualname__)

197:          10 LOAD_CONST           ("按策略从某个键的候选值列表中取值。\n\n    - sequential: 按出现顺序逐个分配，实现「行与行对应」（同一键第 N 次出现取第 N 个值）\n    - first: 永远取第一条\n    - join: 把多条去重后用分隔符拼接\n    ")
              12 STORE_NAME           (__doc__)

203:          14 LOAD_CONST           (('cfg', 'MatchConfig'))
              16 LOAD_CONST           (<Code311 code object __init__ at 0x106eed80270, file matcher_core.py>, line 203)
              18 MAKE_FUNCTION        (annotation)
              20 STORE_NAME           (__init__)

207:          22 LOAD_CONST           (('key', 'tuple[str, ...]', 'hits', 'list[Any]', 'return', 'Any'))
              24 LOAD_CONST           (<Code311 code object pick at 0x106eed80380, file matcher_core.py>, line 207)
              26 MAKE_FUNCTION        (annotation)
              28 STORE_NAME           (pick)
              30 LOAD_CONST           (None)
              32 RETURN_VALUE


# Method Name:       _pick
# Filename:          matcher_core.py
# Argument count:    2
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  6
# Stack size:        4
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        228
# Constants:
#    0: '无状态取值（兼容旧调用）。'
#    1: 1
#    2: 0
#    3: 'join'
#    4: None
#    5: ''
# Names:
#    0: len
#    1: duplicate_policy
#    2: set
#    3: str
#    4: add
#    5: append
#    6: join_sep
#    7: join
# Varnames:
#	hits, cfg, seen, out, h, s
# Positional arguments:
#	hits, cfg
# Local variables:
#    2: seen
#    3: out
#    4: h
#    5: s

228:           0 RESUME               0

230:           2 LOAD_GLOBAL          (NULL + len)
              14 LOAD_FAST            (hits)
              16 PRECALL              1
              20 CALL                 1
              30 LOAD_CONST           (1)
              32 COMPARE_OP           (==)
              38 POP_JUMP_FORWARD_IF_FALSE (to 56)

231:          40 LOAD_FAST            (hits)
              42 LOAD_CONST           (0)
              44 BINARY_SUBSCR
              54 RETURN_VALUE

232:     >>   56 LOAD_FAST            (cfg)
              58 LOAD_ATTR            (duplicate_policy)
              68 LOAD_CONST           ("join")
              70 COMPARE_OP           (==)
              76 POP_JUMP_FORWARD_IF_FALSE (to 302)

233:          78 LOAD_GLOBAL          (NULL + set)
              90 PRECALL              0
              94 CALL                 0
             104 BUILD_LIST           0
             106 STORE_FAST           (out)
             108 STORE_FAST           (seen)

234:         110 LOAD_FAST            (hits)
             112 GET_ITER
             114 FOR_ITER             (to 250)
             116 STORE_FAST           (h)

235:         118 LOAD_FAST            (h)
             120 POP_JUMP_FORWARD_IF_NOT_NONE (to 126)
             122 LOAD_CONST           ("")
             124 JUMP_FORWARD         (to 154)
         >>  126 LOAD_GLOBAL          (NULL + str)
             138 LOAD_FAST            (h)
             140 PRECALL              1
             144 CALL                 1
         >>  154 STORE_FAST           (s)

236:         156 LOAD_FAST            (s)
             158 LOAD_FAST            (seen)
             160 CONTAINS_OP          (not in)
             162 POP_JUMP_FORWARD_IF_FALSE (to 248)

237:         164 LOAD_FAST            (seen)
             166 LOAD_METHOD          (add)
             188 LOAD_FAST            (s)
             190 PRECALL              1
             194 CALL                 1
             204 POP_TOP

238:         206 LOAD_FAST            (out)
             208 LOAD_METHOD          (append)
             230 LOAD_FAST            (s)
             232 PRECALL              1
             236 CALL                 1
             246 POP_TOP
         >>  248 JUMP_BACKWARD        (to 114)

239:     >>  250 LOAD_FAST            (cfg)
             252 LOAD_ATTR            (join_sep)
             262 LOAD_METHOD          (join)
             284 LOAD_FAST            (out)
             286 PRECALL              1
             290 CALL                 1
             300 RETURN_VALUE

240:     >>  302 LOAD_FAST            (hits)
             304 LOAD_CONST           (0)
             306 BINARY_SUBSCR
             316 RETURN_VALUE


# Method Name:       execute_match
# Filename:          matcher_core.py
# Argument count:    2
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  15
# Stack size:        6
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        243
# Constants:
#    0: '执行匹配，把结果写入 A 表副本并保存到 out_path。'
#    1: <Code311 code object <listcomp> at 0x106eed806b0, file matcher_core.py>, line 246
#    2: 0
#    3: 1
#    4: True
#    5: ('min_row', 'values_only')
#    6: ('start',)
#    7: 'idx'
#    8: 'int'
#    9: 'return'
#   10: 'Any'
#   11: <Code311 code object cellv at 0x106eed807c0, file matcher_core.py>, line 262
#   12: <Code311 code object <genexpr> at 0x106eed808d0, file matcher_core.py>, line 264
#   13: ('row', 'column')
#   14: (None, '')
#   15: None
#   16: ('idx', 'int', 'return', 'Any')
# Names:
#    0: _build_b_index
#    1: a_key_cols
#    2: col_to_idx
#    3: a_target_col
#    4: ValuePicker
#    5: load_workbook
#    6: a_path
#    7: a_sheet
#    8: sheetnames
#    9: MatchStats
#   10: enumerate
#   11: iter_rows
#   12: a_header_rows
#   13: total_rows
#   14: max_rows
#   15: tuple
#   16: any
#   17: skipped_empty_key
#   18: get
#   19: unmatched
#   20: matched
#   21: len
#   22: ambiguous
#   23: pick
#   24: cell
#   25: overwrite_target
#   26: value
#   27: filled
#   28: save
#   29: close
# Varnames:
#	cfg, out_path, index, _, a_key_idx, a_target_idx, picker, wb, ws, stats, r, key, hits, result, target_cell
# Positional arguments:
#	cfg, out_path
# Local variables:
#    2: index
#    3: _
#    4: a_key_idx
#    5: a_target_idx
#    6: picker
#    7: wb
#    8: ws
#    9: stats
#   10: r
#   11: key
#   12: hits
#   13: result
#   14: target_cell
# Cell variables:
#    0: cfg
#    1: cellv
#    2: row
               0 MAKE_CELL            (cfg)
               2 MAKE_CELL            (cellv)
               4 MAKE_CELL            (row)

243:           6 RESUME               0

245:           8 LOAD_GLOBAL          (NULL + _build_b_index)
              20 LOAD_DEREF           (cfg)
              22 PRECALL              1
              26 CALL                 1
              36 UNPACK_SEQUENCE      2
              40 STORE_FAST           (index)
              42 STORE_FAST           (_)

246:          44 LOAD_CONST           (<Code311 code object <listcomp> at 0x106eed806b0, file matcher_core.py>, line 246)
              46 MAKE_FUNCTION        (No arguments)
              48 LOAD_DEREF           (cfg)
              50 LOAD_ATTR            (a_key_cols)
              60 GET_ITER
              62 PRECALL              0
              66 CALL                 0
              76 STORE_FAST           (a_key_idx)

247:          78 LOAD_GLOBAL          (NULL + col_to_idx)
              90 LOAD_DEREF           (cfg)
              92 LOAD_ATTR            (a_target_col)
             102 PRECALL              1
             106 CALL                 1
             116 STORE_FAST           (a_target_idx)

248:         118 LOAD_GLOBAL          (NULL + ValuePicker)
             130 LOAD_DEREF           (cfg)
             132 PRECALL              1
             136 CALL                 1
             146 STORE_FAST           (picker)

251:         148 LOAD_GLOBAL          (NULL + load_workbook)
             160 LOAD_DEREF           (cfg)
             162 LOAD_ATTR            (a_path)
             172 PRECALL              1
             176 CALL                 1
             186 STORE_FAST           (wb)

252:         188 NOP

253:         190 LOAD_DEREF           (cfg)
             192 LOAD_ATTR            (a_sheet)
             202 LOAD_FAST            (wb)
             204 LOAD_ATTR            (sheetnames)
             214 CONTAINS_OP          (in)
             216 POP_JUMP_FORWARD_IF_FALSE (to 244)
             218 LOAD_FAST            (wb)
             220 LOAD_DEREF           (cfg)
             222 LOAD_ATTR            (a_sheet)
             232 BINARY_SUBSCR
             242 JUMP_FORWARD         (to 280)
         >>  244 LOAD_FAST            (wb)
             246 LOAD_FAST            (wb)
             248 LOAD_ATTR            (sheetnames)
             258 LOAD_CONST           (0)
             260 BINARY_SUBSCR
             270 BINARY_SUBSCR
         >>  280 STORE_FAST           (ws)

254:         282 LOAD_GLOBAL          (NULL + MatchStats)
             294 PRECALL              0
             298 CALL                 0
             308 STORE_FAST           (stats)

255:         310 LOAD_GLOBAL          (NULL + enumerate)

256:         322 LOAD_FAST            (ws)
             324 LOAD_METHOD          (iter_rows)
             346 LOAD_DEREF           (cfg)
             348 LOAD_ATTR            (a_header_rows)
             358 LOAD_CONST           (1)
             360 BINARY_OP            (+)
             364 LOAD_CONST           (True)
             366 KW_NAMES             (('min_row', 'values_only'))
             368 PRECALL              2
             372 CALL                 2

257:         382 LOAD_DEREF           (cfg)
             384 LOAD_ATTR            (a_header_rows)
             394 LOAD_CONST           (1)
             396 BINARY_OP            (+)

255:         400 KW_NAMES             (('start',))
             402 PRECALL              2
             406 CALL                 2
             416 GET_ITER
             418 EXTENDED_ARG         (256)
             420 FOR_ITER             (to 1004)
             422 UNPACK_SEQUENCE      2
             426 STORE_FAST           (r)
             428 STORE_DEREF          (row)

259:         430 LOAD_FAST            (stats)
             432 COPY                 1
             434 LOAD_ATTR            (total_rows)
             444 LOAD_CONST           (1)
             446 BINARY_OP            (+=)
             450 SWAP                 (TOS <-> TOS1)
             452 STORE_ATTR           (total_rows)

260:         462 LOAD_DEREF           (cfg)
             464 LOAD_ATTR            (max_rows)
             474 POP_JUMP_FORWARD_IF_FALSE (to 512)
             476 LOAD_FAST            (stats)
             478 LOAD_ATTR            (total_rows)
             488 LOAD_DEREF           (cfg)
             490 LOAD_ATTR            (max_rows)
             500 COMPARE_OP           (>)
             506 POP_JUMP_FORWARD_IF_FALSE (to 512)

261:         508 POP_TOP
             510 JUMP_FORWARD         (to 1004)

262:     >>  512 LOAD_CONST           (('idx', 'int', 'return', 'Any'))
             514 LOAD_CLOSURE         (row)
             516 BUILD_TUPLE          1
             518 LOAD_CONST           (<Code311 code object cellv at 0x106eed807c0, file matcher_core.py>, line 262)
             520 MAKE_FUNCTION        (annotation, closure)
             522 STORE_DEREF          (cellv)

264:         524 LOAD_GLOBAL          (NULL + tuple)
             536 LOAD_CLOSURE         (cellv)
             538 LOAD_CLOSURE         (cfg)
             540 BUILD_TUPLE          2
             542 LOAD_CONST           (<Code311 code object <genexpr> at 0x106eed808d0, file matcher_core.py>, line 264)
             544 MAKE_FUNCTION        (closure)
             546 LOAD_FAST            (a_key_idx)
             548 GET_ITER
             550 PRECALL              0
             554 CALL                 0
             564 PRECALL              1
             568 CALL                 1
             578 STORE_FAST           (key)

265:         580 LOAD_GLOBAL          (NULL + any)
             592 LOAD_FAST            (key)
             594 PRECALL              1
             598 CALL                 1
             608 POP_JUMP_FORWARD_IF_TRUE (to 644)

266:         610 LOAD_FAST            (stats)
             612 COPY                 1
             614 LOAD_ATTR            (skipped_empty_key)
             624 LOAD_CONST           (1)
             626 BINARY_OP            (+=)
             630 SWAP                 (TOS <-> TOS1)
             632 STORE_ATTR           (skipped_empty_key)

267:         642 JUMP_BACKWARD        (to 418)

268:     >>  644 LOAD_FAST            (index)
             646 LOAD_METHOD          (get)
             668 LOAD_FAST            (key)
             670 BUILD_LIST           0
             672 PRECALL              2
             676 CALL                 2
             686 STORE_FAST           (hits)

269:         688 LOAD_FAST            (hits)
             690 POP_JUMP_FORWARD_IF_TRUE (to 726)

270:         692 LOAD_FAST            (stats)
             694 COPY                 1
             696 LOAD_ATTR            (unmatched)
             706 LOAD_CONST           (1)
             708 BINARY_OP            (+=)
             712 SWAP                 (TOS <-> TOS1)
             714 STORE_ATTR           (unmatched)

271:         724 JUMP_BACKWARD        (to 418)

272:     >>  726 LOAD_FAST            (stats)
             728 COPY                 1
             730 LOAD_ATTR            (matched)
             740 LOAD_CONST           (1)
             742 BINARY_OP            (+=)
             746 SWAP                 (TOS <-> TOS1)
             748 STORE_ATTR           (matched)

273:         758 LOAD_GLOBAL          (NULL + len)
             770 LOAD_FAST            (hits)
             772 PRECALL              1
             776 CALL                 1
             786 LOAD_CONST           (1)
             788 COMPARE_OP           (>)
             794 POP_JUMP_FORWARD_IF_FALSE (to 828)

274:         796 LOAD_FAST            (stats)
             798 COPY                 1
             800 LOAD_ATTR            (ambiguous)
             810 LOAD_CONST           (1)
             812 BINARY_OP            (+=)
             816 SWAP                 (TOS <-> TOS1)
             818 STORE_ATTR           (ambiguous)

275:     >>  828 LOAD_FAST            (picker)
             830 LOAD_METHOD          (pick)
             852 LOAD_FAST            (key)
             854 LOAD_FAST            (hits)
             856 PRECALL              2
             860 CALL                 2
         >>  870 STORE_FAST           (result)

276:         872 LOAD_FAST            (ws)
             874 LOAD_METHOD          (cell)
             896 LOAD_FAST            (r)
             898 LOAD_FAST            (a_target_idx)
             900 KW_NAMES             (('row', 'column'))
             902 PRECALL              2
             906 CALL                 2
             916 STORE_FAST           (target_cell)

277:         918 LOAD_DEREF           (cfg)
             920 LOAD_ATTR            (overwrite_target)
             930 POP_JUMP_FORWARD_IF_TRUE (to 954)
             932 LOAD_FAST            (target_cell)
             934 LOAD_ATTR            (value)
             944 LOAD_CONST           ((None, ''))
             946 CONTAINS_OP          (not in)
             948 POP_JUMP_FORWARD_IF_FALSE (to 954)

278:         950 EXTENDED_ARG         (256)
             952 JUMP_BACKWARD        (to 418)

279:     >>  954 LOAD_FAST            (result)
             956 LOAD_FAST            (target_cell)
             958 STORE_ATTR           (value)

280:         968 LOAD_FAST            (stats)
             970 COPY                 1
             972 LOAD_ATTR            (filled)
             982 LOAD_CONST           (1)
             984 BINARY_OP            (+=)
             988 SWAP                 (TOS <-> TOS1)
             990 STORE_ATTR           (filled)
            1000 EXTENDED_ARG         (256)
            1002 JUMP_BACKWARD        (to 418)

281:     >> 1004 LOAD_FAST            (wb)
            1006 LOAD_METHOD          (save)
            1028 LOAD_FAST            (out_path)
            1030 PRECALL              1
         >> 1034 CALL                 1
            1044 POP_TOP

282:        1046 LOAD_FAST            (stats)

284:        1048 LOAD_FAST            (wb)
            1050 LOAD_METHOD          (close)
            1072 PRECALL              0
            1076 CALL                 0
            1086 POP_TOP
            1088 RETURN_VALUE
            1090 PUSH_EXC_INFO
            1092 LOAD_FAST            (wb)
            1094 LOAD_METHOD          (close)
            1116 PRECALL              0
            1120 CALL                 0
            1130 POP_TOP
            1132 RERAISE              0
            1134 COPY                 3
            1136 POP_EXCEPT
            1138 RERAISE              1

ExceptionTable:
  190 to 1046 -> 1090 [0]
  1090 to 1132 -> 1134 [1] lasti

# Method Name:       <listcomp>
# Filename:          matcher_core.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  2
# Stack size:        5
# Flags:             0x01000013 (0x1000000 | NESTED | NEWLOCALS | OPTIMIZED)
# First Line:        128
# Names:
#    0: col_to_idx
# Varnames:
#	.0, c
# Positional arguments:
#	.0
# Local variables:
#    1: c

128:           0 RESUME               0
               2 BUILD_LIST           0
               4 LOAD_FAST            (.0)
               6 FOR_ITER             (to 42)
               8 STORE_FAST           (c)
              10 LOAD_GLOBAL          (NULL + col_to_idx)
              22 LOAD_FAST            (c)
              24 PRECALL              1
              28 CALL                 1
              38 LIST_APPEND          2
              40 JUMP_BACKWARD        (to 6)
         >>   42 RETURN_VALUE


# Method Name:       cellv
# Filename:          matcher_core.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  1
# Stack size:        4
# Flags:             0x01000013 (0x1000000 | NESTED | NEWLOCALS | OPTIMIZED)
# First Line:        135
# Constants:
#    0: None
#    1: 1
# Names:
#    0: len
# Varnames:
#	idx
# Positional arguments:
#	idx
# Free variables:
#    0: row
               0 COPY_FREE_VARS       1

135:           2 RESUME               0

136:           4 LOAD_FAST            (idx)
               6 LOAD_CONST           (1)
               8 BINARY_OP            (-)
              12 LOAD_GLOBAL          (NULL + len)
              24 LOAD_DEREF           (row)
              26 PRECALL              1
              30 CALL                 1
              40 COMPARE_OP           (<)
              46 POP_JUMP_FORWARD_IF_FALSE (to 70)
              48 LOAD_DEREF           (row)
              50 LOAD_FAST            (idx)
              52 LOAD_CONST           (1)
              54 BINARY_OP            (-)
              58 BINARY_SUBSCR
              68 JUMP_FORWARD         (to 72)
         >>   70 LOAD_CONST           (None)
         >>   72 RETURN_VALUE


# Method Name:       <genexpr>
# Filename:          matcher_core.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  2
# Stack size:        6
# Flags:             0x01000033 (0x1000000 | GENERATOR | NESTED | NEWLOCALS | OPTIMIZED)
# First Line:        137
# Constants:
#    0: ('ignore_case', 'trim')
#    1: None
# Names:
#    0: normalize
#    1: ignore_case
#    2: trim
# Varnames:
#	.0, i
# Positional arguments:
#	.0
# Local variables:
#    1: i
# Free variables:
#    0: cellv
#    1: cfg
               0 COPY_FREE_VARS       2

137:           2 RETURN_GENERATOR
               4 POP_TOP
               6 RESUME               0
               8 LOAD_FAST            (.0)
              10 FOR_ITER             (to 94)
              12 STORE_FAST           (i)
              14 LOAD_GLOBAL          (NULL + normalize)
              26 PUSH_NULL
              28 LOAD_DEREF           (cellv)
              30 LOAD_FAST            (i)
              32 PRECALL              1
              36 CALL                 1
              46 LOAD_DEREF           (cfg)
              48 LOAD_ATTR            (ignore_case)
              58 LOAD_DEREF           (cfg)
              60 LOAD_ATTR            (trim)
              70 KW_NAMES             (('ignore_case', 'trim'))
              72 PRECALL              3
              76 CALL                 3
              86 YIELD_VALUE
              88 RESUME               1
              90 POP_TOP
              92 JUMP_BACKWARD        (to 10)
         >>   94 LOAD_CONST           (None)
              96 RETURN_VALUE


# Method Name:       <listcomp>
# Filename:          matcher_core.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  2
# Stack size:        5
# Flags:             0x01000013 (0x1000000 | NESTED | NEWLOCALS | OPTIMIZED)
# First Line:        150
# Names:
#    0: col_to_idx
# Varnames:
#	.0, c
# Positional arguments:
#	.0
# Local variables:
#    1: c

150:           0 RESUME               0
               2 BUILD_LIST           0
               4 LOAD_FAST            (.0)
               6 FOR_ITER             (to 42)
               8 STORE_FAST           (c)
              10 LOAD_GLOBAL          (NULL + col_to_idx)
              22 LOAD_FAST            (c)
              24 PRECALL              1
              28 CALL                 1
              38 LIST_APPEND          2
              40 JUMP_BACKWARD        (to 6)
         >>   42 RETURN_VALUE


# Method Name:       cellv
# Filename:          matcher_core.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  1
# Stack size:        4
# Flags:             0x01000013 (0x1000000 | NESTED | NEWLOCALS | OPTIMIZED)
# First Line:        162
# Constants:
#    0: None
#    1: 1
# Names:
#    0: len
# Varnames:
#	idx
# Positional arguments:
#	idx
# Free variables:
#    0: row
               0 COPY_FREE_VARS       1

162:           2 RESUME               0

163:           4 LOAD_FAST            (idx)
               6 LOAD_CONST           (1)
               8 BINARY_OP            (-)
              12 LOAD_GLOBAL          (NULL + len)
              24 LOAD_DEREF           (row)
              26 PRECALL              1
              30 CALL                 1
              40 COMPARE_OP           (<)
              46 POP_JUMP_FORWARD_IF_FALSE (to 70)
              48 LOAD_DEREF           (row)
              50 LOAD_FAST            (idx)
              52 LOAD_CONST           (1)
              54 BINARY_OP            (-)
              58 BINARY_SUBSCR
              68 JUMP_FORWARD         (to 72)
         >>   70 LOAD_CONST           (None)
         >>   72 RETURN_VALUE


# Method Name:       <genexpr>
# Filename:          matcher_core.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  2
# Stack size:        6
# Flags:             0x01000033 (0x1000000 | GENERATOR | NESTED | NEWLOCALS | OPTIMIZED)
# First Line:        164
# Constants:
#    0: ('ignore_case', 'trim')
#    1: None
# Names:
#    0: normalize
#    1: ignore_case
#    2: trim
# Varnames:
#	.0, i
# Positional arguments:
#	.0
# Local variables:
#    1: i
# Free variables:
#    0: cellv
#    1: cfg
               0 COPY_FREE_VARS       2

164:           2 RETURN_GENERATOR
               4 POP_TOP
               6 RESUME               0
               8 LOAD_FAST            (.0)
              10 FOR_ITER             (to 94)
              12 STORE_FAST           (i)
              14 LOAD_GLOBAL          (NULL + normalize)
              26 PUSH_NULL
              28 LOAD_DEREF           (cellv)
              30 LOAD_FAST            (i)
              32 PRECALL              1
              36 CALL                 1
              46 LOAD_DEREF           (cfg)
              48 LOAD_ATTR            (ignore_case)
              58 LOAD_DEREF           (cfg)
              60 LOAD_ATTR            (trim)
              70 KW_NAMES             (('ignore_case', 'trim'))
              72 PRECALL              3
              76 CALL                 3
              86 YIELD_VALUE
              88 RESUME               1
              90 POP_TOP
              92 JUMP_BACKWARD        (to 10)
         >>   94 LOAD_CONST           (None)
              96 RETURN_VALUE


# Method Name:       <listcomp>
# Filename:          matcher_core.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  2
# Stack size:        5
# Flags:             0x01000013 (0x1000000 | NESTED | NEWLOCALS | OPTIMIZED)
# First Line:        183
# Varnames:
#	.0, i
# Positional arguments:
#	.0
# Local variables:
#    1: i
# Free variables:
#    0: cellv
               0 COPY_FREE_VARS       1

183:           2 RESUME               0
               4 BUILD_LIST           0
               6 LOAD_FAST            (.0)
               8 FOR_ITER             (to 36)
              10 STORE_FAST           (i)
              12 PUSH_NULL
              14 LOAD_DEREF           (cellv)
              16 LOAD_FAST            (i)
              18 PRECALL              1
              22 CALL                 1
              32 LIST_APPEND          2
              34 JUMP_BACKWARD        (to 8)
         >>   36 RETURN_VALUE


# Method Name:       __init__
# Filename:          matcher_core.py
# Argument count:    2
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  2
# Stack size:        2
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        203
# Constants:
#    0: None
# Names:
#    0: cfg
#    1: cursors
# Varnames:
#	self, cfg
# Positional arguments:
#	self, cfg

203:           0 RESUME               0

204:           2 LOAD_FAST            (cfg)
               4 LOAD_FAST            (self)
               6 STORE_ATTR           (cfg)

205:          16 BUILD_MAP            0
              18 LOAD_FAST            (self)
              20 STORE_ATTR           (cursors)
              30 LOAD_CONST           (None)
              32 RETURN_VALUE


# Method Name:       pick
# Filename:          matcher_core.py
# Argument count:    3
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  10
# Stack size:        5
# Flags:             0x01000003 (0x1000000 | NEWLOCALS | OPTIMIZED)
# First Line:        207
# Constants:
#    0: None
#    1: 1
#    2: 0
#    3: 'join'
#    4: ''
#    5: 'sequential'
# Names:
#    0: len
#    1: cfg
#    2: duplicate_policy
#    3: set
#    4: str
#    5: add
#    6: append
#    7: join_sep
#    8: join
#    9: cursors
#   10: get
# Varnames:
#	self, key, hits, policy, seen, out, h, s, i, val
# Positional arguments:
#	self, key, hits
# Local variables:
#    3: policy
#    4: seen
#    5: out
#    6: h
#    7: s
#    8: i
#    9: val

207:           0 RESUME               0

208:           2 LOAD_GLOBAL          (NULL + len)
              14 LOAD_FAST            (hits)
              16 PRECALL              1
              20 CALL                 1
              30 LOAD_CONST           (1)
              32 COMPARE_OP           (==)
              38 POP_JUMP_FORWARD_IF_FALSE (to 56)

209:          40 LOAD_FAST            (hits)
              42 LOAD_CONST           (0)
              44 BINARY_SUBSCR
              54 RETURN_VALUE

210:     >>   56 LOAD_FAST            (self)
              58 LOAD_ATTR            (cfg)
              68 LOAD_ATTR            (duplicate_policy)
              78 STORE_FAST           (policy)

211:          80 LOAD_FAST            (policy)
              82 LOAD_CONST           ("join")
              84 COMPARE_OP           (==)
              90 POP_JUMP_FORWARD_IF_FALSE (to 326)

212:          92 LOAD_GLOBAL          (NULL + set)
             104 PRECALL              0
             108 CALL                 0
             118 BUILD_LIST           0
             120 STORE_FAST           (out)
             122 STORE_FAST           (seen)

213:         124 LOAD_FAST            (hits)
             126 GET_ITER
             128 FOR_ITER             (to 264)
             130 STORE_FAST           (h)

214:         132 LOAD_FAST            (h)
             134 POP_JUMP_FORWARD_IF_NOT_NONE (to 140)
             136 LOAD_CONST           ("")
             138 JUMP_FORWARD         (to 168)
         >>  140 LOAD_GLOBAL          (NULL + str)
             152 LOAD_FAST            (h)
             154 PRECALL              1
             158 CALL                 1
         >>  168 STORE_FAST           (s)

215:         170 LOAD_FAST            (s)
             172 LOAD_FAST            (seen)
             174 CONTAINS_OP          (not in)
             176 POP_JUMP_FORWARD_IF_FALSE (to 262)

216:         178 LOAD_FAST            (seen)
             180 LOAD_METHOD          (add)
             202 LOAD_FAST            (s)
             204 PRECALL              1
             208 CALL                 1
             218 POP_TOP

217:         220 LOAD_FAST            (out)
             222 LOAD_METHOD          (append)
             244 LOAD_FAST            (s)
             246 PRECALL              1
             250 CALL                 1
             260 POP_TOP
         >>  262 JUMP_BACKWARD        (to 128)

218:     >>  264 LOAD_FAST            (self)
             266 LOAD_ATTR            (cfg)
             276 LOAD_ATTR            (join_sep)
             286 LOAD_METHOD          (join)
             308 LOAD_FAST            (out)
             310 PRECALL              1
             314 CALL                 1
             324 RETURN_VALUE

219:     >>  326 LOAD_FAST            (policy)
             328 LOAD_CONST           ("sequential")
             330 COMPARE_OP           (==)
             336 POP_JUMP_FORWARD_IF_FALSE (to 470)

220:         338 LOAD_FAST            (self)
             340 LOAD_ATTR            (cursors)
             350 LOAD_METHOD          (get)
             372 LOAD_FAST            (key)
             374 LOAD_CONST           (0)
             376 PRECALL              2
             380 CALL                 2
             390 STORE_FAST           (i)

221:         392 LOAD_FAST            (hits)
             394 LOAD_FAST            (i)
             396 LOAD_GLOBAL          (NULL + len)
             408 LOAD_FAST            (hits)
             410 PRECALL              1
             414 CALL                 1
             424 BINARY_OP            (%)
             428 BINARY_SUBSCR
             438 STORE_FAST           (val)

222:         440 LOAD_FAST            (i)
             442 LOAD_CONST           (1)
             444 BINARY_OP            (+)
             448 LOAD_FAST            (self)
             450 LOAD_ATTR            (cursors)
             460 LOAD_FAST            (key)
             462 STORE_SUBSCR

223:         466 LOAD_FAST            (val)
             468 RETURN_VALUE

225:     >>  470 LOAD_FAST            (hits)
             472 LOAD_CONST           (0)
             474 BINARY_SUBSCR
             484 RETURN_VALUE


# Method Name:       <listcomp>
# Filename:          matcher_core.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  2
# Stack size:        5
# Flags:             0x01000013 (0x1000000 | NESTED | NEWLOCALS | OPTIMIZED)
# First Line:        246
# Names:
#    0: col_to_idx
# Varnames:
#	.0, c
# Positional arguments:
#	.0
# Local variables:
#    1: c

246:           0 RESUME               0
               2 BUILD_LIST           0
               4 LOAD_FAST            (.0)
               6 FOR_ITER             (to 42)
               8 STORE_FAST           (c)
              10 LOAD_GLOBAL          (NULL + col_to_idx)
              22 LOAD_FAST            (c)
              24 PRECALL              1
              28 CALL                 1
              38 LIST_APPEND          2
              40 JUMP_BACKWARD        (to 6)
         >>   42 RETURN_VALUE


# Method Name:       cellv
# Filename:          matcher_core.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  1
# Stack size:        4
# Flags:             0x01000013 (0x1000000 | NESTED | NEWLOCALS | OPTIMIZED)
# First Line:        262
# Constants:
#    0: None
#    1: 1
# Names:
#    0: len
# Varnames:
#	idx
# Positional arguments:
#	idx
# Free variables:
#    0: row
               0 COPY_FREE_VARS       1

262:           2 RESUME               0

263:           4 LOAD_FAST            (idx)
               6 LOAD_CONST           (1)
               8 BINARY_OP            (-)
              12 LOAD_GLOBAL          (NULL + len)
              24 LOAD_DEREF           (row)
              26 PRECALL              1
              30 CALL                 1
              40 COMPARE_OP           (<)
              46 POP_JUMP_FORWARD_IF_FALSE (to 70)
              48 LOAD_DEREF           (row)
              50 LOAD_FAST            (idx)
              52 LOAD_CONST           (1)
              54 BINARY_OP            (-)
              58 BINARY_SUBSCR
              68 JUMP_FORWARD         (to 72)
         >>   70 LOAD_CONST           (None)
         >>   72 RETURN_VALUE


# Method Name:       <genexpr>
# Filename:          matcher_core.py
# Argument count:    1
# Position-only argument count: 0
# Keyword-only arguments: 0
# Number of locals:  2
# Stack size:        6
# Flags:             0x01000033 (0x1000000 | GENERATOR | NESTED | NEWLOCALS | OPTIMIZED)
# First Line:        264
# Constants:
#    0: ('ignore_case', 'trim')
#    1: None
# Names:
#    0: normalize
#    1: ignore_case
#    2: trim
# Varnames:
#	.0, i
# Positional arguments:
#	.0
# Local variables:
#    1: i
# Free variables:
#    0: cellv
#    1: cfg
               0 COPY_FREE_VARS       2

264:           2 RETURN_GENERATOR
               4 POP_TOP
               6 RESUME               0
               8 LOAD_FAST            (.0)
              10 FOR_ITER             (to 94)
              12 STORE_FAST           (i)
              14 LOAD_GLOBAL          (NULL + normalize)
              26 PUSH_NULL
              28 LOAD_DEREF           (cellv)
              30 LOAD_FAST            (i)
              32 PRECALL              1
              36 CALL                 1
              46 LOAD_DEREF           (cfg)
              48 LOAD_ATTR            (ignore_case)
              58 LOAD_DEREF           (cfg)
              60 LOAD_ATTR            (trim)
              70 KW_NAMES             (('ignore_case', 'trim'))
              72 PRECALL              3
              76 CALL                 3
              86 YIELD_VALUE
              88 RESUME               1
              90 POP_TOP
              92 JUMP_BACKWARD        (to 10)
         >>   94 LOAD_CONST           (None)
              96 RETURN_VALUE

