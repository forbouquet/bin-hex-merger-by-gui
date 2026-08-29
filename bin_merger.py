import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import json
import os

APP_NAME = "BinHexMerger"
CONFIG_FILENAME = "bin_merger_last_config.json"
PRIMARY_CONFIG_DIR = os.path.join(os.environ.get("PROGRAMDATA") or r"C:\ProgramData", APP_NAME)
FALLBACK_CONFIG_DIR = os.path.join(os.environ.get("APPDATA") or os.path.dirname(os.path.abspath(__file__)), APP_NAME)

def get_app_dir():
    return PRIMARY_CONFIG_DIR

def get_config_file():
    return os.path.join(get_app_dir(), CONFIG_FILENAME)

def get_config_candidates():
    candidates = [
        os.path.join(PRIMARY_CONFIG_DIR, CONFIG_FILENAME),
        os.path.join(FALLBACK_CONFIG_DIR, CONFIG_FILENAME),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), CONFIG_FILENAME),
    ]
    return candidates

CONFIG_FILE = get_config_file()

class BinMergeApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Bin/Hex 拼接工具")
        self.root.geometry("920x560")

        # 文件列表，每项: (file_path, start_addr_int, file_size, segments)
        # segments 为列表 [(offset, bytes), ...]，offset 是文件内部偏移
        self.file_list = []

        # ========== 顶部：最终文件大小设置 ==========
        frame_size = ttk.LabelFrame(root, text="最终生成文件设置")
        frame_size.pack(fill="x", padx=10, pady=8)

        ttk.Label(frame_size, text="文件大小:").grid(row=0, column=0, padx=5, pady=8, sticky="e")
        self.size_var = tk.StringVar(value="1")
        self.size_entry = ttk.Entry(frame_size, textvariable=self.size_var, width=12)
        self.size_entry.grid(row=0, column=1, padx=5)

        self.unit_var = tk.StringVar(value="MB")
        unit_combo = ttk.Combobox(frame_size, textvariable=self.unit_var,
                                  values=["B", "KB", "MB"], state="readonly", width=6)
        unit_combo.grid(row=0, column=2, padx=5)
        unit_combo.current(2)

        ttk.Label(frame_size, text="扇区大小:").grid(row=0, column=3, padx=(20, 5), pady=8, sticky="e")
        self.sector_size_var = tk.StringVar(value="4")
        self.sector_entry = ttk.Entry(frame_size, textvariable=self.sector_size_var, width=8)
        self.sector_entry.grid(row=0, column=4, padx=5)
        ttk.Label(frame_size, text="KB").grid(row=0, column=5, padx=5)

        ttk.Button(frame_size, text="导入上次文件配置", command=self.import_last_config).grid(
            row=0, column=6, padx=(10, 5))

        ttk.Label(frame_size, text="(超出此大小将报错，间隙自动填充 0xFF)").grid(
            row=0, column=7, padx=15, sticky="w")

        self.size_entry.bind("<FocusOut>", lambda e: self.save_last_config())
        self.size_entry.bind("<Return>", lambda e: self.save_last_config())
        unit_combo.bind("<<ComboboxSelected>>", lambda e: self.save_last_config())
        self.sector_entry.bind("<FocusOut>", lambda e: self.on_sector_change())
        self.sector_entry.bind("<Return>", lambda e: self.on_sector_change())

        # ========== 中部：文件列表 ==========
        frame_files = ttk.LabelFrame(root, text="待拼接文件列表 (点击地址可修改，其余列点击可复制文字)")
        frame_files.pack(fill="both", expand=True, padx=10, pady=5)

        columns = ("filename", "addr", "size", "end_addr", "sector_align")
        self.tree = ttk.Treeview(frame_files, columns=columns, show="headings", height=10)
        self.tree.heading("filename", text="文件路径")
        self.tree.heading("addr", text="起始地址 (Hex)")
        self.tree.heading("size", text="文件大小 (字节)")
        self.tree.heading("end_addr", text="结束地址 (Hex)")
        self.tree.heading("sector_align", text="临近扇区 (Hex)")

        self.tree.column("filename", width=300)
        self.tree.column("addr", width=140, anchor="center")
        self.tree.column("size", width=120, anchor="center")
        self.tree.column("end_addr", width=140, anchor="center")
        self.tree.column("sector_align", width=140, anchor="center")

        self.tree.pack(side="left", fill="both", expand=True, padx=5, pady=5)

        scrollbar = ttk.Scrollbar(frame_files, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")

        self.tree.bind("<Button-1>", self.on_cell_click)
        self.tree.bind("<Control-c>", self.copy_selected_addr)

        # 操作按钮区
        frame_btn = ttk.Frame(root)
        frame_btn.pack(fill="x", padx=10, pady=5)

        ttk.Button(frame_btn, text="添加文件", command=self.add_file).pack(side="left", padx=5)
        ttk.Button(frame_btn, text="删除选中", command=self.remove_file).pack(side="left", padx=5)
        ttk.Button(frame_btn, text="清空列表", command=self.clear_list).pack(side="left", padx=5)

        self.total_size_var = tk.StringVar(value="总拼接文件大小: 0 B")
        tk.Label(
            frame_btn,
            textvariable=self.total_size_var,
            fg="#C00000",
            font=("微软雅黑", 11, "bold")
        ).pack(side="left", padx=(22, 0))

        # ========== 底部：输出与生成 ==========
        frame_out = ttk.LabelFrame(root, text="输出设置")
        frame_out.pack(fill="x", padx=10, pady=8)

        ttk.Label(frame_out, text="输出位置:").grid(row=0, column=0, padx=5, pady=8, sticky="e")
        self.out_path_var = tk.StringVar()
        ttk.Entry(frame_out, textvariable=self.out_path_var).grid(row=0, column=1, sticky="we", padx=5)
        ttk.Button(frame_out, text="浏览", command=self.choose_output).grid(row=0, column=2, padx=5)
        frame_out.columnconfigure(1, weight=1)

        style = ttk.Style()
        style.configure("BigGenerate.TButton", font=("微软雅黑", 13, "bold"), padding=12)
        ttk.Button(root, text="开始生成", command=self.generate_bin,
                   style="BigGenerate.TButton").pack(pady=15, ipadx=20, ipady=5)

        self.status_var = tk.StringVar(value="就绪 | 临近扇区为结束地址向上对齐到扇区边界的参考地址")
        ttk.Label(root, textvariable=self.status_var, foreground="gray").pack(pady=2)

    # ---------- 工具：格式化地址 ----------
    @staticmethod
    def format_addr(addr):
        return f"0x{(addr >> 16) & 0xFFFF:04X}_{addr & 0xFFFF:04X}"

    @staticmethod
    def parse_hex_addr(addr_text):
        if isinstance(addr_text, int):
            addr_value = addr_text
        else:
            addr_clean = str(addr_text).strip().replace('_', '').replace('0x', '').replace('0X', '')
            addr_value = int(addr_clean, 16)
        if addr_value < 0:
            raise ValueError
        return addr_value

    # ---------- 扇区对齐 ----------
    @staticmethod
    def align_to_sector(addr, sector_bytes):
        if sector_bytes <= 0:
            return addr
        return ((addr + sector_bytes - 1) // sector_bytes) * sector_bytes

    def get_sector_bytes(self, report_error=False):
        try:
            sector_kb = float(self.sector_size_var.get())
            sector_bytes = int(sector_kb * 1024)
            if sector_bytes <= 0:
                raise ValueError
            return sector_bytes
        except ValueError:
            if report_error:
                messagebox.showerror("错误", "扇区大小必须是大于 0 的数字，单位为 KB")
            return None

    @staticmethod
    def format_bytes(size):
        if size < 1024:
            return f"{size} B"
        if size < 1024 * 1024:
            return f"{size / 1024:.2f} KB"
        return f"{size / (1024 * 1024):.2f} MB"

    @staticmethod
    def _write_ff_fill(handle, count, chunk_size=65536):
        chunk = b"\xFF" * min(chunk_size, max(count, 1))
        remaining = count
        while remaining > 0:
            to_write = chunk if remaining >= len(chunk) else b"\xFF" * remaining
            handle.write(to_write)
            remaining -= len(to_write)

    @staticmethod
    def _validate_hex_record(byte_data, line_no):
        if len(byte_data) < 5:
            raise ValueError(f"HEX 文件第 {line_no} 行记录太短")

        data_len = byte_data[0]
        expected_len = 5 + data_len
        if len(byte_data) != expected_len:
            raise ValueError(
                f"HEX 文件第 {line_no} 行长度不匹配，声明 {data_len} 字节数据，实际 {len(byte_data) - 5} 字节"
            )

        if sum(byte_data) & 0xFF != 0:
            raise ValueError(f"HEX 文件第 {line_no} 行校验和错误")

    @staticmethod
    def _parse_hex_addr_record(byte_data, line_no):
        record_type = byte_data[3]
        if record_type == 0x04:  # 扩展线性地址
            if byte_data[0] != 2:
                raise ValueError(f"HEX 文件第 {line_no} 行扩展线性地址记录长度必须为 2")
            return ((byte_data[4] << 8) | byte_data[5]) << 16
        if record_type == 0x02:  # 扩展段地址
            if byte_data[0] != 2:
                raise ValueError(f"HEX 文件第 {line_no} 行扩展段地址记录长度必须为 2")
            return ((byte_data[4] << 8) | byte_data[5]) << 4
        return None

    def update_total_size_label(self):
        total_size = sum(item[2] for item in self.file_list)
        self.total_size_var.set(f"总拼接文件大小: {self.format_bytes(total_size)} ({total_size} 字节)")

    def on_sector_change(self):
        if self.refresh_tree(report_error=True):
            self.save_last_config()

    def save_last_config(self):
        if not self.file_list:
            return

        config = {
            "version": 1,
            "final_size_value": self.size_var.get().strip(),
            "final_size_unit": self.unit_var.get(),
            "sector_size_kb": self.sector_size_var.get().strip(),
            "output_path": self.out_path_var.get().strip(),
            "files": [
                {
                    "path": fp,
                    "start_addr": addr
                }
                for fp, addr, _size, _segs in self.file_list
            ]
        }

        try:
            last_error = None
            for target in [os.path.join(PRIMARY_CONFIG_DIR, CONFIG_FILENAME),
                           os.path.join(FALLBACK_CONFIG_DIR, CONFIG_FILENAME)]:
                try:
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    with open(target, 'w', encoding='utf-8') as f:
                        json.dump(config, f, ensure_ascii=False, indent=2)
                    return
                except Exception as e:
                    last_error = e
            if last_error is not None:
                self.status_var.set(f"保存上次配置失败: {last_error}")
        except Exception as e:
            self.status_var.set(f"保存上次配置失败: {e}")

    def import_last_config(self):
        config_file = next((path for path in get_config_candidates() if os.path.exists(path)), None)
        if config_file is None:
            messagebox.showwarning("提示", "没有找到上次文件配置")
            return

        if self.file_list:
            confirmed = messagebox.askyesno("确认导入", "导入上次文件配置会替换当前列表，是否继续？")
            if not confirmed:
                return

        try:
            with open(config_file, 'r', encoding='utf-8') as f:
                config = json.load(f)
        except Exception as e:
            messagebox.showerror("错误", f"读取上次文件配置失败:\n{e}")
            return

        files = config.get("files")
        if not isinstance(files, list) or not files:
            messagebox.showwarning("提示", "上次文件配置中没有可导入的文件")
            return

        old_size = self.size_var.get()
        old_unit = self.unit_var.get()
        old_sector = self.sector_size_var.get()
        old_output = self.out_path_var.get()

        self.size_var.set(str(config.get("final_size_value", old_size)))
        unit = config.get("final_size_unit", old_unit)
        self.unit_var.set(unit if unit in ("B", "KB", "MB") else old_unit)
        self.sector_size_var.set(str(config.get("sector_size_kb", old_sector)))
        self.out_path_var.set(str(config.get("output_path", old_output)))

        if self.get_sector_bytes(report_error=True) is None:
            self.size_var.set(old_size)
            self.unit_var.set(old_unit)
            self.sector_size_var.set(old_sector)
            self.out_path_var.set(old_output)
            return

        imported_files = []
        skipped_files = []
        for item in files:
            if not isinstance(item, dict):
                skipped_files.append("配置项格式错误")
                continue

            fp = str(item.get("path", "")).strip()
            if not fp or not os.path.isfile(fp):
                skipped_files.append(fp or "空文件路径")
                continue

            try:
                start_addr = self.parse_hex_addr(item.get("start_addr", 0))
                segments = self.load_file_content(fp)
            except Exception as e:
                skipped_files.append(f"{fp} ({e})")
                continue

            if not segments:
                skipped_files.append(f"{fp} (文件为空)")
                continue

            file_size = segments[-1][0] + len(segments[-1][1])
            imported_files.append((fp, start_addr, file_size, segments))

        if not imported_files:
            self.size_var.set(old_size)
            self.unit_var.set(old_unit)
            self.sector_size_var.set(old_sector)
            self.out_path_var.set(old_output)
            messagebox.showwarning("提示", "没有成功导入任何文件，请确认上次配置中的文件仍然存在")
            return

        self.file_list = imported_files
        self.refresh_tree(report_error=True)
        self.status_var.set(f"已导入上次文件配置: {len(imported_files)} 个文件")
        self.save_last_config()

        if skipped_files:
            preview = "\n".join(skipped_files[:5])
            more = "" if len(skipped_files) <= 5 else f"\n...另有 {len(skipped_files) - 5} 项未导入"
            messagebox.showwarning(
                "部分文件未导入",
                f"已导入 {len(imported_files)} 个文件，以下文件未导入:\n{preview}{more}"
            )
        else:
            messagebox.showinfo("成功", f"已导入上次文件配置，共 {len(imported_files)} 个文件")

    # ---------- Ctrl+C 复制起始地址 ----------
    def copy_selected_addr(self, event):
        sel = self.tree.selection()
        if not sel:
            return
        item = sel[0]
        addr_text = self.tree.item(item, "values")[1]
        self.root.clipboard_clear()
        self.root.clipboard_append(addr_text)
        self.status_var.set(f"已复制起始地址: {addr_text}")

    # ---------- 单元格点击编辑/复制 ----------
    def on_cell_click(self, event):
        region = self.tree.identify("region", event.x, event.y)
        if region != "cell":
            self._destroy_cell_entry()
            return

        row_id = self.tree.identify_row(event.y)
        col_id = self.tree.identify_column(event.x)
        if not row_id or not col_id:
            return

        col_index = int(col_id.replace('#', '')) - 1
        cell_text = self.tree.item(row_id, 'values')[col_index]

        self._destroy_cell_entry()

        bbox = self.tree.bbox(row_id, col_id)
        if not bbox:
            return
        x, y, width, height = bbox

        self.cell_entry = ttk.Entry(self.tree)
        self.cell_entry.place(x=x, y=y, width=width, height=height)
        self.cell_entry.insert(0, cell_text)
        self.cell_entry.select_range(0, tk.END)
        self.cell_entry.focus_set()

        if col_index != 1:  # 只有地址列可编辑
            self.cell_entry.configure(state="readonly")

        self.cell_entry.bind("<FocusOut>", lambda e: self._finish_cell_edit(row_id, col_index))
        self.cell_entry.bind("<Return>", lambda e: self._finish_cell_edit(row_id, col_index))
        self.cell_entry.bind("<Escape>", lambda e: self._cancel_cell_edit())

    def _destroy_cell_entry(self):
        if hasattr(self, 'cell_entry') and self.cell_entry.winfo_exists():
            self.cell_entry.destroy()
            del self.cell_entry

    def _finish_cell_edit(self, row_id, col_index):
        if not hasattr(self, 'cell_entry'):
            return

        if col_index == 1:
            new_text = self.cell_entry.get().strip()
            self._destroy_cell_entry()
            try:
                new_addr = self.parse_hex_addr(new_text)
            except ValueError:
                messagebox.showerror("错误", "无效的十六进制地址格式")
                self.refresh_tree()
                return

            row_index = self.tree.index(row_id)
            fp, _, fsize, segs = self.file_list[row_index]
            self.file_list[row_index] = (fp, new_addr, fsize, segs)
            self.refresh_tree()
            self.save_last_config()
            self.status_var.set("地址已更新，结束地址与临近扇区已自动重算")
        else:
            self._destroy_cell_entry()

    def _cancel_cell_edit(self):
        self._destroy_cell_entry()

    # ---------- 解析 Intel HEX，返回数据段列表 ----------
    def read_hex_file(self, filepath):
        """解析 Intel HEX 文件，返回 segments 列表 [(offset, bytes), ...]，offset 是相对文件内最小地址的偏移"""
        records = {}  # 绝对地址 -> 数据块
        base_addr = 0
        with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
            for line_no, line in enumerate(f, 1):
                line = line.strip()
                if not line.startswith(':'):
                    continue
                hex_str = line[1:]
                try:
                    byte_data = bytes.fromhex(hex_str)
                except ValueError:
                    raise ValueError(f"HEX 文件第 {line_no} 行不是合法十六进制")

                self._validate_hex_record(byte_data, line_no)

                addr = (byte_data[1] << 8) | byte_data[2]
                record_type = byte_data[3]

                addr_base = self._parse_hex_addr_record(byte_data, line_no)
                if addr_base is not None:
                    base_addr = addr_base
                    continue

                if record_type == 0x00:  # 数据记录
                    abs_addr = base_addr + addr
                    records[abs_addr] = byte_data[4:4 + byte_data[0]]

                elif record_type == 0x01:  # 结束记录
                    break
                elif record_type in (0x03, 0x05):  # 起始地址记录，忽略
                    continue
                else:
                    raise ValueError(f"HEX 文件第 {line_no} 行包含不支持的记录类型 0x{record_type:02X}")

        if not records:
            return []

        min_addr = min(records.keys())
        segments = []
        for abs_addr, data in records.items():
            offset = abs_addr - min_addr
            segments.append((offset, bytes(data)))
        segments.sort(key=lambda x: x[0])
        return segments

    # ---------- 加载文件内容为段列表 ----------
    def load_file_content(self, filepath):
        ext = os.path.splitext(filepath)[1].lower()
        if ext == '.hex':
            return self.read_hex_file(filepath)
        else:
            with open(filepath, 'rb') as f:
                content = f.read()
            return [(0, content)]  # bin 文件只有一个段，偏移为 0

    # ---------- 添加文件 ----------
    def add_file(self):
        files = filedialog.askopenfilenames(
            title="选择 bin 或 hex 文件",
            filetypes=[("二进制/HEX文件", "*.bin *.hex"), ("所有文件", "*.*")]
        )
        if not files:
            return

        sector_bytes = self.get_sector_bytes(report_error=True)
        if sector_bytes is None:
            return
        if self.file_list:
            default_start_addr = self.align_to_sector(
                self.file_list[-1][1] + self.file_list[-1][2],
                sector_bytes
            )
        else:
            default_start_addr = 0

        for fp in files:
            # 地址输入窗口
            addr_win = tk.Toplevel(self.root)
            addr_win.title("设置起始地址")
            addr_win.geometry("340x140")
            addr_win.transient(self.root)
            addr_win.resizable(False, False)

            addr_win.update_idletasks()
            root_x = self.root.winfo_rootx()
            root_y = self.root.winfo_rooty()
            root_w = self.root.winfo_width()
            root_h = self.root.winfo_height()
            win_w = addr_win.winfo_width()
            win_h = addr_win.winfo_height()
            x = root_x + (root_w - win_w) // 2
            y = root_y + (root_h - win_h) // 2
            addr_win.geometry(f"+{x}+{y}")

            addr_win.grab_set()

            ttk.Label(addr_win, text=f"文件: {os.path.basename(fp)}\n请输入起始地址(十六进制，支持下划线):").pack(pady=10)
            addr_var = tk.StringVar(value=self.format_addr(default_start_addr))
            entry = ttk.Entry(addr_win, textvariable=addr_var, width=22, font=("Consolas", 11))
            entry.pack(pady=5)
            entry.select_range(0, tk.END)
            entry.focus_set()

            result = {"addr": None}

            def on_ok():
                result["addr"] = addr_var.get().strip()
                addr_win.destroy()

            btn_frame = ttk.Frame(addr_win)
            btn_frame.pack(pady=8)
            ttk.Button(btn_frame, text="确定", command=on_ok, width=10).pack()
            addr_win.bind("<Return>", lambda e: on_ok())
            self.root.wait_window(addr_win)

            addr_str = result["addr"]
            if addr_str is None:
                continue

            try:
                start_addr = self.parse_hex_addr(addr_str)
            except ValueError:
                messagebox.showerror("错误", f"无效的十六进制地址: {addr_str}")
                return

            try:
                segments = self.load_file_content(fp)
            except Exception as e:
                messagebox.showerror("错误", f"读取文件失败:\n{e}")
                return

            if not segments:
                messagebox.showwarning("提示", f"文件为空，跳过: {os.path.basename(fp)}")
                continue

            # 计算文件跨度（从第一个字节到最后一个字节的区间）
            file_size = segments[-1][0] + len(segments[-1][1])
            self.file_list.append((fp, start_addr, file_size, segments))
            self.refresh_tree()
            self.save_last_config()
            default_start_addr = self.align_to_sector(start_addr + file_size, sector_bytes)

    def remove_file(self):
        sel = self.tree.selection()
        if not sel:
            return
        indices = [self.tree.index(item) for item in sel]
        for i in sorted(indices, reverse=True):
            del self.file_list[i]
        self.refresh_tree()
        self.save_last_config()

    def clear_list(self):
        self.file_list.clear()
        self.refresh_tree()

    def refresh_tree(self, report_error=False):
        sector_bytes = self.get_sector_bytes(report_error=report_error)
        if sector_bytes is None:
            return False

        for item in self.tree.get_children():
            self.tree.delete(item)

        sorted_list = sorted(self.file_list, key=lambda x: x[1])
        self.file_list = sorted_list
        for fp, addr, size, segs in sorted_list:
            end_addr = addr + size
            align_addr = self.align_to_sector(end_addr, sector_bytes)
            self.tree.insert("", "end", values=(
                fp,
                self.format_addr(addr),
                size,
                self.format_addr(end_addr),
                self.format_addr(align_addr)
            ))
        self.update_total_size_label()
        return True

    def choose_output(self):
        path = filedialog.asksaveasfilename(
            title="保存为",
            defaultextension=".bin",
            filetypes=[("BIN文件", "*.bin")]
        )
        if path:
            self.out_path_var.set(path)
            self.save_last_config()

    # ---------- 核心生成 ----------
    def generate_bin(self):
        if not self.file_list:
            messagebox.showwarning("提示", "请先添加文件")
            return

        sector_bytes = self.get_sector_bytes(report_error=True)
        if sector_bytes is None:
            return

        out_path = self.out_path_var.get().strip()
        if not out_path:
            messagebox.showwarning("提示", "请选择输出文件路径")
            return

        try:
            size_val = float(self.size_var.get())
        except ValueError:
            messagebox.showerror("错误", "文件大小必须为数字")
            return

        unit = self.unit_var.get()
        if unit == "B":
            total_size = int(size_val)
        elif unit == "KB":
            total_size = int(size_val * 1024)
        elif unit == "MB":
            total_size = int(size_val * 1024 * 1024)
        else:
            total_size = int(size_val)

        if total_size <= 0:
            messagebox.showerror("错误", "文件大小必须大于 0")
            return

        # 排序并检查重叠、越界
        sorted_files = sorted(self.file_list, key=lambda x: x[1])
        prev_end = 0
        for fp, addr, fsize, segs in sorted_files:
            if addr < 0:
                messagebox.showerror("错误", f"地址不能为负:\n{fp}\n地址: {self.format_addr(addr)}")
                return
            if addr < prev_end:
                messagebox.showerror(
                    "错误",
                    f"文件地址重叠!\n{os.path.basename(fp)} ({self.format_addr(addr)})\n"
                    f"与前一文件末尾 {self.format_addr(prev_end)} 重叠"
                )
                return
            end_addr = addr + fsize
            if end_addr > total_size:
                messagebox.showerror(
                    "错误",
                    f"文件超出最终大小限制!\n{os.path.basename(fp)}\n"
                    f"结束地址: {self.format_addr(end_addr)}\n限制大小: {self.format_addr(total_size)} ({total_size} 字节)"
                )
                return
            prev_end = end_addr

        temp_path = out_path + ".tmp"
        try:
            self.status_var.set("正在生成...")
            self.root.update_idletasks()

            try:
                os.remove(temp_path)
            except FileNotFoundError:
                pass

            with open(temp_path, 'wb') as f:
                cursor = 0
                for fp, addr, fsize, segments in sorted_files:
                    for offset, data in segments:
                        dest_addr = addr + offset
                        end_dest = dest_addr + len(data)

                        if dest_addr < cursor:
                            raise ValueError(f"数据段重叠: {os.path.basename(fp)} 偏移 {self.format_addr(offset)}")
                        if end_dest > total_size:
                            raise ValueError(f"数据段越界: {os.path.basename(fp)} 偏移 {self.format_addr(offset)}")

                        if cursor < dest_addr:
                            self._write_ff_fill(f, dest_addr - cursor)
                            cursor = dest_addr

                        f.write(data)
                        cursor = end_dest

                if cursor < total_size:
                    self._write_ff_fill(f, total_size - cursor)

            os.replace(temp_path, out_path)
            self.save_last_config()
            self.status_var.set(f"生成成功! 输出: {out_path}")
            messagebox.showinfo("成功", f"文件已生成:\n{out_path}\n大小: {total_size} 字节")

        except Exception as e:
            try:
                os.remove(temp_path)
            except FileNotFoundError:
                pass
            self.status_var.set("生成失败")
            messagebox.showerror("错误", f"生成失败:\n{e}")

if __name__ == "__main__":
    root = tk.Tk()
    try:
        style = ttk.Style()
        if "vista" in style.theme_names():
            style.theme_use("vista")
    except Exception:
        pass
    app = BinMergeApp(root)
    root.mainloop()
