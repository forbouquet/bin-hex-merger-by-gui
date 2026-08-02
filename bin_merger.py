import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import os

class BinMergeApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Bin/Hex 拼接工具")
        self.root.geometry("920x560")

        # 文件列表
        self.file_list = []  # 每项: (file_path, start_addr_int, file_size)

        # ========== 顶部：最终文件大小设置 ==========
        frame_size = ttk.LabelFrame(root, text="最终生成文件设置")
        frame_size.pack(fill="x", padx=10, pady=8)

        # 文件大小设置
        ttk.Label(frame_size, text="文件大小:").grid(row=0, column=0, padx=5, pady=8, sticky="e")
        self.size_var = tk.StringVar(value="1")
        ttk.Entry(frame_size, textvariable=self.size_var, width=12).grid(row=0, column=1, padx=5)

        self.unit_var = tk.StringVar(value="MB")
        unit_combo = ttk.Combobox(frame_size, textvariable=self.unit_var, 
                                  values=["B", "KB", "MB"], state="readonly", width=6)
        unit_combo.grid(row=0, column=2, padx=5)
        unit_combo.current(2)

        # 扇区大小设置
        ttk.Label(frame_size, text="扇区大小:").grid(row=0, column=3, padx=(20, 5), pady=8, sticky="e")
        self.sector_size_var = tk.StringVar(value="4")
        self.sector_entry = ttk.Entry(frame_size, textvariable=self.sector_size_var, width=8)
        self.sector_entry.grid(row=0, column=4, padx=5)
        ttk.Label(frame_size, text="KB").grid(row=0, column=5, padx=5)

        # 提示文字
        ttk.Label(frame_size, text="(超出此大小将报错，间隙自动填充 0xFF)").grid(
            row=0, column=6, padx=15, sticky="w")

        # 扇区大小修改后自动刷新表格的临近扇区
        self.sector_entry.bind("<FocusOut>", lambda e: self.refresh_tree())
        self.sector_entry.bind("<Return>", lambda e: self.refresh_tree())

        # ========== 中部：文件列表 ==========
        frame_files = ttk.LabelFrame(root, text="待拼接文件列表 (点击地址可修改，其余列点击可复制文字)")
        frame_files.pack(fill="both", expand=True, padx=10, pady=5)

        # 表格：新增临近扇区列
        columns = ("filename", "addr", "size", "end_addr", "sector_align")
        self.tree = ttk.Treeview(frame_files, columns=columns, show="headings", height=10)
        self.tree.heading("filename", text="文件路径")
        self.tree.heading("addr", text="起始地址 (Hex)")
        self.tree.heading("size", text="文件大小 (字节)")
        self.tree.heading("end_addr", text="结束地址 (Hex)")
        self.tree.heading("sector_align", text="临近扇区 (Hex)")
        
        # 调整列宽
        self.tree.column("filename", width=300)
        self.tree.column("addr", width=140, anchor="center")
        self.tree.column("size", width=120, anchor="center")
        self.tree.column("end_addr", width=140, anchor="center")
        self.tree.column("sector_align", width=140, anchor="center")
        
        self.tree.pack(side="left", fill="both", expand=True, padx=5, pady=5)

        scrollbar = ttk.Scrollbar(frame_files, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")

        # 绑定：点击单元格进入可复制/编辑状态
        self.tree.bind("<Button-1>", self.on_cell_click)
        # 保留整行 Ctrl+C 复制起始地址功能
        self.tree.bind("<Control-c>", self.copy_selected_addr)

        # 操作按钮区
        frame_btn = ttk.Frame(root)
        frame_btn.pack(fill="x", padx=10, pady=5)

        ttk.Button(frame_btn, text="添加文件", command=self.add_file).pack(side="left", padx=5)
        ttk.Button(frame_btn, text="删除选中", command=self.remove_file).pack(side="left", padx=5)
        ttk.Button(frame_btn, text="清空列表", command=self.clear_list).pack(side="left", padx=5)

        # ========== 底部：输出与生成 ==========
        frame_out = ttk.LabelFrame(root, text="输出设置")
        frame_out.pack(fill="x", padx=10, pady=8)

        ttk.Label(frame_out, text="输出文件:").grid(row=0, column=0, padx=5, pady=8, sticky="e")
        self.out_path_var = tk.StringVar()
        ttk.Entry(frame_out, textvariable=self.out_path_var).grid(row=0, column=1, sticky="we", padx=5)
        ttk.Button(frame_out, text="浏览", command=self.choose_output).grid(row=0, column=2, padx=5)
        frame_out.columnconfigure(1, weight=1)

        # 放大加粗的生成按钮
        style = ttk.Style()
        style.configure("BigGenerate.TButton", font=("微软雅黑", 13, "bold"), padding=12)
        ttk.Button(root, text="开始生成", command=self.generate_bin, 
                   style="BigGenerate.TButton").pack(pady=15, ipadx=20, ipady=5)

        self.status_var = tk.StringVar(value="就绪 | 临近扇区为结束地址向上对齐到扇区边界的参考地址")
        ttk.Label(root, textvariable=self.status_var, foreground="gray").pack(pady=2)

    # ---------- 工具：格式化地址为 0xXXXX_XXXX 样式 ----------
    @staticmethod
    def format_addr(addr):
        """将整数地址格式化为 0x0000_0000 样式"""
        return f"0x{(addr >> 16) & 0xFFFF:04X}_{addr & 0xFFFF:04X}"

    # ---------- 工具：计算向上扇区对齐地址 ----------
    @staticmethod
    def align_to_sector(addr, sector_bytes):
        """将地址向上对齐到扇区边界"""
        if sector_bytes <= 0:
            return addr
        return ((addr + sector_bytes - 1) // sector_bytes) * sector_bytes

    # ---------- 整行 Ctrl+C 复制起始地址 ----------
    def copy_selected_addr(self, event):
        sel = self.tree.selection()
        if not sel:
            return
        item = sel[0]
        addr_text = self.tree.item(item, "values")[1]
        self.root.clipboard_clear()
        self.root.clipboard_append(addr_text)
        self.status_var.set(f"已复制起始地址: {addr_text}")

    # ---------- 点击单元格：弹出编辑/复制框 ----------
    def on_cell_click(self, event):
        # 判断点击的是否为单元格区域
        region = self.tree.identify("region", event.x, event.y)
        if region != "cell":
            self._destroy_cell_entry()
            return

        row_id = self.tree.identify_row(event.y)
        col_id = self.tree.identify_column(event.x)
        if not row_id or not col_id:
            return

        # 列索引从0开始
        col_index = int(col_id.replace('#', '')) - 1
        # 获取单元格当前文本
        cell_text = self.tree.item(row_id, 'values')[col_index]

        # 销毁已存在的编辑框
        self._destroy_cell_entry()

        # 获取单元格的位置和尺寸
        bbox = self.tree.bbox(row_id, col_id)
        if not bbox:
            return
        x, y, width, height = bbox

        # 创建临时输入框，覆盖在单元格上
        self.cell_entry = ttk.Entry(self.tree)
        self.cell_entry.place(x=x, y=y, width=width, height=height)
        self.cell_entry.insert(0, cell_text)
        self.cell_entry.select_range(0, tk.END)
        self.cell_entry.focus_set()

        # 仅起始地址列（索引1）可编辑，其余列设为只读（仅可复制）
        if col_index != 1:
            self.cell_entry.configure(state="readonly")

        # 绑定事件
        self.cell_entry.bind("<FocusOut>", lambda e: self._finish_cell_edit(row_id, col_index))
        self.cell_entry.bind("<Return>", lambda e: self._finish_cell_edit(row_id, col_index))
        self.cell_entry.bind("<Escape>", lambda e: self._cancel_cell_edit())

    def _destroy_cell_entry(self):
        if hasattr(self, 'cell_entry') and self.cell_entry.winfo_exists():
            self.cell_entry.destroy()
            del self.cell_entry

    def _finish_cell_edit(self, row_id, col_index):
        """结束编辑：仅地址列会保存修改，其余列仅用于复制"""
        if not hasattr(self, 'cell_entry'):
            return
        
        # 仅起始地址列处理修改逻辑
        if col_index == 1:
            new_text = self.cell_entry.get().strip()
            self._destroy_cell_entry()
            try:
                # 支持带下划线、带0x前缀的地址
                addr_clean = new_text.replace('_', '').replace('0x', '').replace('0X', '')
                new_addr = int(addr_clean, 16)
            except ValueError:
                messagebox.showerror("错误", "无效的十六进制地址格式")
                self.refresh_tree()
                return

            # 更新列表数据并刷新（结束地址、临近扇区自动重算）
            row_index = self.tree.index(row_id)
            fp, _, fsize = self.file_list[row_index]
            self.file_list[row_index] = (fp, new_addr, fsize)
            self.refresh_tree()
            self.status_var.set("地址已更新，结束地址与临近扇区已自动重算")
        else:
            # 非编辑列直接销毁
            self._destroy_cell_entry()

    def _cancel_cell_edit(self):
        self._destroy_cell_entry()

    # ---------- 工具方法：解析 hex 文件为字节数据 ----------
    def read_hex_file(self, filepath):
        """解析 Intel HEX 文件，返回 bytes 数据"""
        data = bytearray()
        base_addr = 0
        with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
            for line in f:
                line = line.strip()
                if not line.startswith(':'):
                    continue
                hex_str = line[1:]
                try:
                    byte_data = bytes.fromhex(hex_str)
                except ValueError:
                    continue
                if len(byte_data) < 5:
                    continue

                data_len = byte_data[0]
                addr = (byte_data[1] << 8) | byte_data[2]
                record_type = byte_data[3]

                if record_type == 0x00:  # 数据记录
                    abs_addr = base_addr + addr
                    end = abs_addr + data_len
                    if len(data) < end:
                        data.extend(b'\x00' * (end - len(data)))
                    data[abs_addr:abs_addr + data_len] = byte_data[4:4 + data_len]

                elif record_type == 0x04:  # 扩展线性地址
                    base_addr = ((byte_data[4] << 8) | byte_data[5]) << 16

                elif record_type == 0x01:  # 结束记录
                    break
        return bytes(data)

    # ---------- 读取文件内容 ----------
    def load_file_content(self, filepath):
        ext = os.path.splitext(filepath)[1].lower()
        if ext == '.hex':
            return self.read_hex_file(filepath)
        else:
            with open(filepath, 'rb') as f:
                return f.read()

    # ---------- 添加文件 ----------
    def add_file(self):
        files = filedialog.askopenfilenames(
            title="选择 bin 或 hex 文件",
            filetypes=[("二进制/HEX文件", "*.bin *.hex"), ("所有文件", "*.*")]
        )
        if not files:
            return

        for fp in files:
            # 弹出对话框输入起始地址
            addr_win = tk.Toplevel(self.root)
            addr_win.title("设置起始地址")
            addr_win.geometry("340x140")
            addr_win.transient(self.root)
            addr_win.resizable(False, False)

            # 窗口居中显示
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
            addr_var = tk.StringVar(value="0x0000_0000")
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

            # 支持带下划线的地址输入
            addr_clean = addr_str.replace('_', '').replace('0x', '').replace('0X', '')
            try:
                start_addr = int(addr_clean, 16)
            except ValueError:
                messagebox.showerror("错误", f"无效的十六进制地址: {addr_str}")
                return

            try:
                content = self.load_file_content(fp)
            except Exception as e:
                messagebox.showerror("错误", f"读取文件失败:\n{e}")
                return

            file_size = len(content)
            self.file_list.append((fp, start_addr, file_size))
            self.refresh_tree()

    def remove_file(self):
        sel = self.tree.selection()
        if not sel:
            return
        indices = [self.tree.index(item) for item in sel]
        for i in sorted(indices, reverse=True):
            del self.file_list[i]
        self.refresh_tree()

    def clear_list(self):
        self.file_list.clear()
        self.refresh_tree()

    def refresh_tree(self):
        # 先获取扇区大小（字节）
        try:
            sector_kb = float(self.sector_size_var.get())
            sector_bytes = int(sector_kb * 1024)
            if sector_bytes <= 0:
                raise ValueError
        except ValueError:
            sector_bytes = 4096  # 输入非法时默认4KB

        for item in self.tree.get_children():
            self.tree.delete(item)
        # 按地址排序
        sorted_list = sorted(self.file_list, key=lambda x: x[1])
        self.file_list = sorted_list
        for fp, addr, size in sorted_list:
            end_addr = addr + size
            align_addr = self.align_to_sector(end_addr, sector_bytes)
            self.tree.insert("", "end", values=(
                fp, 
                self.format_addr(addr), 
                size, 
                self.format_addr(end_addr),
                self.format_addr(align_addr)
            ))

    def choose_output(self):
        path = filedialog.asksaveasfilename(
            title="保存为",
            defaultextension=".bin",
            filetypes=[("BIN文件", "*.bin")]
        )
        if path:
            self.out_path_var.set(path)

    # ---------- 核心生成逻辑 ----------
    def generate_bin(self):
        if not self.file_list:
            messagebox.showwarning("提示", "请先添加文件")
            return

        out_path = self.out_path_var.get().strip()
        if not out_path:
            messagebox.showwarning("提示", "请选择输出文件路径")
            return

        # 解析最终大小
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

        # 检查地址重叠与越界
        sorted_files = sorted(self.file_list, key=lambda x: x[1])
        prev_end = 0
        for fp, addr, fsize in sorted_files:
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

        # 开始构建
        try:
            self.status_var.set("正在生成...")
            self.root.update_idletasks()

            # 全部填充 0xFF
            output = bytearray([0xFF] * total_size)

            for fp, addr, fsize in sorted_files:
                content = self.load_file_content(fp)
                output[addr:addr + len(content)] = content

            with open(out_path, 'wb') as f:
                f.write(output)

            self.status_var.set(f"生成成功! 输出: {out_path}")
            messagebox.showinfo("成功", f"文件已生成:\n{out_path}\n大小: {len(output)} 字节")

        except Exception as e:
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