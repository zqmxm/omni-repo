from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from core import FUNCTION_MAP, discover_inputs, output_path_for
import pdf_tools


class ProcessWorker(QThread):
    progress = Signal(int, int, str)
    log = Signal(str)
    itemDone = Signal(str, bool, str)
    allDone = Signal(int, int)

    def __init__(self, paths: list[str], function_key: str, output_dir: str,
                 options: dict | None = None, parent=None):
        super().__init__(parent)
        self.paths = paths
        self.function_key = function_key
        self.output_dir = Path(output_dir)
        self.options = options or {}
        self._stopped = False

    def stop(self) -> None:
        self._stopped = True

    def _cb(self, current: int, total: int, message: str) -> None:
        if not self._stopped:
            self.progress.emit(max(0, current), max(1, total), message)

    def run(self) -> None:  # noqa: D102
        files = discover_inputs(self.paths, recursive=bool(self.options.get("recursive", True)))
        if not files:
            self.log.emit("没有找到可处理的文件。")
            self.allDone.emit(0, 0)
            return

        ok, fail = 0, 0
        try:
            if self.function_key == "merge_pdfs":
                ok, fail = self._merge(files)
            elif self.function_key == "images_to_pdf":
                ok, fail = self._images_to_pdf(files)
            else:
                for path in files:
                    if self._stopped:
                        break
                    success, message = self._process_one(path)
                    if success:
                        ok += 1
                    else:
                        fail += 1
                    self.itemDone.emit(path.name, success, message)
        except Exception as exc:  # 兜底，避免线程崩溃
            fail += 1
            self.log.emit(f"处理中断：{exc}")
        self.allDone.emit(ok, fail)

    def _merge(self, files: list[Path]) -> tuple[int, int]:
        item = FUNCTION_MAP[self.function_key]
        target = output_path_for(files[0], self.output_dir, item.suffix, "_合并")
        self.log.emit(f"合并 {len(files)} 个 PDF → {target.name}")
        pdf_tools.merge_pdfs(files, target, progress=self._cb)
        self.itemDone.emit(f"{len(files)} 个文件", True, str(target))
        return 1, 0

    def _images_to_pdf(self, files: list[Path]) -> tuple[int, int]:
        item = FUNCTION_MAP[self.function_key]
        groups: dict[str, list[Path]] = defaultdict(list)
        for path in files:
            groups[str(path.parent)].append(path)
        ok = fail = 0
        for parent, group in groups.items():
            if self._stopped:
                break
            target = output_path_for(group[0], self.output_dir, item.suffix, "_图片合并")
            self.log.emit(f"合并 {len(group)} 张图片 → {target.name}")
            try:
                pdf_tools.images_to_pdf(group, target, dpi=int(self.options.get("dpi", 150)),
                                        progress=self._cb)
                ok += 1
                self.itemDone.emit(Path(parent).name, True, str(target))
            except Exception as exc:
                fail += 1
                self.itemDone.emit(Path(parent).name, False, str(exc))
        return ok, fail

    def _process_one(self, path: Path) -> tuple[bool, str]:
        item = FUNCTION_MAP[self.function_key]
        key = self.function_key
        dpi = int(self.options.get("dpi", 150))
        ocr = bool(self.options.get("ocr", False))
        password = str(self.options.get("password", ""))
        watermark = str(self.options.get("watermark", ""))
        page_range = str(self.options.get("page_range", ""))
        rect_text = str(self.options.get("rect", ""))
        image_format = str(self.options.get("image_format", "png")).lower()

        if item.out_mode == "folder":
            target = self.output_dir / f"{path.stem}_{item.name.replace(' ', '')}"
            target.mkdir(parents=True, exist_ok=True)
        else:
            target = output_path_for(path, self.output_dir, item.suffix)

        self.log.emit(f"开始处理：{path.name}")

        if key == "pdf_to_word":
            pdf_tools.pdf_to_word(path, target, dpi=dpi, ocr=ocr, progress=self._cb)
        elif key == "word_to_pdf":
            pdf_tools.word_to_pdf(path, target, progress=self._cb)
        elif key == "pdf_to_excel":
            pdf_tools.pdf_to_excel(path, target, progress=self._cb)
        elif key == "excel_to_pdf":
            pdf_tools.excel_to_pdf(path, target, progress=self._cb)
        elif key == "pdf_to_ppt":
            pdf_tools.pdf_to_ppt(path, target, dpi=dpi, progress=self._cb)
        elif key == "ppt_to_pdf":
            pdf_tools.ppt_to_pdf(path, target, progress=self._cb)
        elif key == "pdf_to_images":
            pdf_tools.pdf_to_images(path, target, fmt=image_format, dpi=dpi, progress=self._cb)
        elif key == "merge_pdfs":
            pdf_tools.merge_pdfs([path], target, progress=self._cb)
        elif key == "split_pdf":
            pdf_tools.split_pdf(path, target, page_range=page_range, progress=self._cb)
        elif key == "compress_pdf":
            pdf_tools.compress_pdf(path, target, progress=self._cb)
        elif key == "extract_text":
            pdf_tools.extract_text(path, target, ocr=ocr, progress=self._cb)
        elif key == "remove_handwriting":
            pdf_tools.remove_handwriting(path, target, dpi=dpi, progress=self._cb)
        elif key == "remove_watermark":
            pdf_tools.remove_watermark(path, target, keyword=watermark, dpi=dpi, progress=self._cb)
        elif key == "smart_erase":
            pdf_tools.smart_erase(path, target, rect_text=rect_text, page_range=page_range,
                                  dpi=dpi, progress=self._cb)
        elif key == "encrypt_decrypt":
            pdf_tools.encrypt_decrypt(path, target, mode=self.options.get("crypt_mode", "encrypt"),
                                      password=password, progress=self._cb)
        else:
            raise RuntimeError(f"未知功能：{key}")

        message = f"已输出：{target}"
        self.log.emit(message)
        return True, message
