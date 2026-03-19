import customtkinter as ctk
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import sqlite3
import datetime
import pandas as pd
import os
import json
import shutil
from tkcalendar import DateEntry  # 必须先 pip install tkcalendar

# ==================== 配置区域 ====================
APP_NAME = "峻星机电 - 工具库存管理系统 v6.0"
AUTHOR = "制作人: cjp"
DB_NAME = "junxing_tools_v5.db"
ADMIN_PASSWORD = "8888"
CONFIG_FILE = "window_config.json"

# 设置外观
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("dark-blue")


# ==================== 数据库管理类 ====================
class DatabaseManager:
    def __init__(self):
        self.conn = sqlite3.connect(DB_NAME)
        self.cursor = self.conn.cursor()
        self.create_tables()

    def create_tables(self):
        self.cursor.execute('''
                            CREATE TABLE IF NOT EXISTS products
                            (
                                id
                                INTEGER
                                PRIMARY
                                KEY
                                AUTOINCREMENT,
                                category
                                TEXT,
                                name
                                TEXT
                                NOT
                                NULL,
                                model
                                TEXT,
                                quantity
                                INTEGER
                                DEFAULT
                                0,
                                unit
                                TEXT,
                                purchase_price
                                REAL
                                DEFAULT
                                0.0,
                                retail_price
                                REAL
                                DEFAULT
                                0.0,
                                note
                                TEXT
                            )
                            ''')
        self.cursor.execute('''
                            CREATE TABLE IF NOT EXISTS logs
                            (
                                id
                                INTEGER
                                PRIMARY
                                KEY
                                AUTOINCREMENT,
                                action_type
                                TEXT,
                                product_name
                                TEXT,
                                model
                                TEXT,
                                change_qty
                                INTEGER,
                                unit_price
                                REAL,
                                cost_price
                                REAL,
                                total_money
                                REAL,
                                current_stock
                                INTEGER,
                                date_time
                                TEXT,
                                operator
                                TEXT
                                DEFAULT
                                'Admin',
                                note
                                TEXT
                            )
                            ''')
        self.conn.commit()

    def get_all_categories(self):
        self.cursor.execute("SELECT DISTINCT category FROM products")
        return [row[0] for row in self.cursor.fetchall() if row[0]]

    def fetch_inventory(self, search_query="", category_filter="全部"):
        sql = "SELECT * FROM products WHERE 1=1"
        params = []
        if category_filter and category_filter != "全部":
            sql += " AND category = ?"
            params.append(category_filter)
        if search_query:
            sql += " AND (name LIKE ? OR model LIKE ?)"
            query_str = f"%{search_query}%"
            params.extend([query_str, query_str])
        self.cursor.execute(sql, params)
        return self.cursor.fetchall()

    def get_product_by_id(self, pid):
        self.cursor.execute("SELECT * FROM products WHERE id=?", (pid,))
        return self.cursor.fetchone()

    def add_product(self, category, name, model, qty, unit, p_price, r_price, note):
        self.cursor.execute('''
                            INSERT INTO products (category, name, model, quantity, unit, purchase_price, retail_price,
                                                  note)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                            ''', (category, name, model, qty, unit, p_price, r_price, note))
        self.conn.commit()

    def update_product_info(self, pid, category, name, model, qty, unit, p_price, r_price, note):
        self.cursor.execute('''
                            UPDATE products
                            SET category=?,
                                name=?,
                                model=?,
                                quantity=?,
                                unit=?,
                                purchase_price=?,
                                retail_price=?,
                                note=?
                            WHERE id = ?
                            ''', (category, name, model, qty, unit, p_price, r_price, note, pid))
        self.conn.commit()

    def update_stock(self, product_id, change_qty, action_type, actual_unit_price, op_note="", supplier=""):
        self.cursor.execute("SELECT name, model, quantity, purchase_price FROM products WHERE id=?", (product_id,))
        res = self.cursor.fetchone()
        if not res: return False, "未找到产品"
        name, model, current_qty, cost_price = res
        new_qty = current_qty + change_qty
        if new_qty < 0: return False, f"库存不足！当前只有 {current_qty}"

        total_money = actual_unit_price * abs(change_qty)
        log_cost_price = cost_price

        if action_type == "入库":
            self.cursor.execute("UPDATE products SET quantity = ?, purchase_price = ?, note = ? WHERE id = ?",
                                (new_qty, actual_unit_price, supplier, product_id))
            log_cost_price = actual_unit_price
        else:
            self.cursor.execute("UPDATE products SET quantity = ? WHERE id = ?", (new_qty, product_id))

        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.cursor.execute('''
                            INSERT INTO logs (action_type, product_name, model, change_qty, unit_price, cost_price,
                                              total_money, current_stock, date_time, note)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            ''',
                            (action_type, name, model, abs(change_qty), actual_unit_price, log_cost_price, total_money,
                             new_qty, timestamp, op_note))
        self.conn.commit()
        return True, "操作成功"

    def fetch_filtered_logs(self, start_date="", end_date="", keyword=""):
        # 修改查询，返回 ID，用于报表双击编辑
        sql = "SELECT id, date_time, action_type, product_name, model, change_qty, unit_price, total_money, note FROM logs WHERE 1=1"
        params = []
        if start_date:
            sql += " AND date_time >= ?"
            params.append(f"{start_date} 00:00:00")
        if end_date:
            sql += " AND date_time <= ?"
            params.append(f"{end_date} 23:59:59")
        if keyword:
            sql += " AND (product_name LIKE ? OR model LIKE ?)"
            p = f"%{keyword}%"
            params.extend([p, p])
        sql += " ORDER BY id DESC"
        if not start_date and not end_date and not keyword:
            sql += " LIMIT 100"
        self.cursor.execute(sql, params)
        return self.cursor.fetchall()

    def get_period_analysis(self, period="day"):
        now = datetime.datetime.now()
        if period == "day":
            date_str = now.strftime("%Y-%m-%d")
        elif period == "month":
            date_str = now.strftime("%Y-%m")
        elif period == "year":
            date_str = now.strftime("%Y")
        else:
            date_str = now.strftime("%Y-%m-%d")

        self.cursor.execute('''
                            SELECT action_type,
                                   product_name,
                                   model,
                                   change_qty,
                                   unit_price,
                                   total_money,
                                   cost_price,
                                   date_time,
                                   note
                            FROM logs
                            WHERE date_time LIKE ?
                            ORDER BY id DESC
                            ''', (f"{date_str}%",))

        logs = self.cursor.fetchall()

        income = 0.0
        expenditure = 0.0
        profit = 0.0
        processed_logs = []

        for row in logs:
            action = row[0]
            qty = row[3]
            price = row[4] if row[4] else 0.0
            total = row[5] if row[5] else 0.0
            cost = row[6] if row[6] else 0.0

            row_profit = 0.0

            if action == "出库":
                income += total
                row_profit = (price - cost) * qty
                profit += row_profit
            elif action == "入库":
                expenditure += total

            processed_logs.append(row + (row_profit,))

        return income, expenditure, profit, processed_logs

    def get_turnover_stats(self):
        self.cursor.execute('''
                            SELECT product_name,
                                   model,
                                   SUM(change_qty)                             as sold_qty,
                                   SUM(total_money)                            as revenue,
                                   SUM((unit_price - cost_price) * change_qty) as total_profit
                            FROM logs
                            WHERE action_type = '出库'
                            GROUP BY product_name, model
                            ORDER BY total_profit DESC
                            ''')
        return self.cursor.fetchall()

    def backup_database(self, target_path):
        try:
            bck = sqlite3.connect(target_path)
            self.conn.backup(bck)
            bck.close()
            return True, "备份成功"
        except Exception as e:
            return False, str(e)

    def import_excel_data(self, file_path):
        try:
            df = pd.read_excel(file_path)
            if "名称" not in df.columns: return False, "Excel缺少[名称]列"
            count = 0
            for _, row in df.iterrows():
                name = str(row.get("名称", "")).strip()
                if not name: continue
                cat = str(row.get("分类", "默认分类"))
                model = str(row.get("型号", ""))
                qty = int(row.get("数量", 0))
                unit = str(row.get("单位", "个"))
                p_price = float(row.get("进货价", 0.0))
                r_price = float(row.get("零售价", 0.0))
                note = str(row.get("供货商", row.get("备注", "")))
                self.add_product(cat, name, model, qty, unit, p_price, r_price, note)
                count += 1
            self.save_data()
            return True, f"成功导入 {count} 条数据"
        except Exception as e:
            return False, str(e)

    def export_data(self):
        return pd.read_sql_query("SELECT * FROM products", self.conn)

    def export_logs(self, start_date="", end_date="", keyword=""):
        sql = "SELECT * FROM logs WHERE 1=1"
        params = []
        if start_date:
            sql += " AND date_time >= ?"
            params.append(f"{start_date} 00:00:00")
        if end_date:
            sql += " AND date_time <= ?"
            params.append(f"{end_date} 23:59:59")
        if keyword:
            sql += " AND (product_name LIKE ? OR model LIKE ?)"
            p = f"%{keyword}%"
            params.extend([p, p])
        sql += " ORDER BY id DESC"
        return pd.read_sql_query(sql, self.conn, params=params)

    def save_data(self):
        self.conn.commit()

    def close(self):
        self.conn.close()


# ==================== 主界面逻辑 ====================
class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.db = DatabaseManager()
        self.title(APP_NAME)

        self.load_window_settings()
        self.protocol("WM_DELETE_WINDOW", self.on_close)

        self.font_title = ("Microsoft YaHei UI", 36, "bold")
        self.font_header = ("Microsoft YaHei UI", 28, "bold")
        self.font_btn = ("Microsoft YaHei UI", 22)
        self.font_text = ("Microsoft YaHei UI", 20)
        self.font_table = ("Microsoft YaHei UI", 20)

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.setup_sidebar()
        self.setup_main_area()
        self.show_directory_frame()

    def load_window_settings(self):
        try:
            with open(CONFIG_FILE, "r") as f:
                settings = json.load(f)
                if settings.get("maximized", False):
                    self.after(0, lambda: self.state('zoomed'))
                else:
                    self.geometry(settings.get("geometry", "1200x800"))
        except (FileNotFoundError, json.JSONDecodeError):
            self.after(0, lambda: self.state('zoomed'))

    def on_close(self):
        try:
            settings = {
                "maximized": self.state() == "zoomed",
                "geometry": self.geometry()
            }
            with open(CONFIG_FILE, "w") as f:
                json.dump(settings, f)
        except Exception as e:
            print(f"Error saving settings: {e}")
        self.destroy()

    def setup_sidebar(self):
        self.sidebar = ctk.CTkFrame(self, width=280, corner_radius=0)
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_rowconfigure(10, weight=1)
        ctk.CTkLabel(self.sidebar, text="峻星机电", font=("Microsoft YaHei UI", 40, "bold"), text_color="#3B8ED0").pack(
            pady=(50, 10))
        ctk.CTkLabel(self.sidebar, text="管理系统 v6.0", font=("Microsoft YaHei UI", 22)).pack(pady=(0, 50))
        self.create_nav_btn("工具目录", self.show_directory_frame)
        self.create_nav_btn("入库 / 出库", self.show_operation_frame)
        self.create_nav_btn("经营分析", self.show_analysis_frame)
        self.create_nav_btn("数据报表", self.show_report_frame)
        ctk.CTkButton(self.sidebar, text="退出系统", command=self.on_close, font=self.font_btn, fg_color="#C62828",
                      hover_color="#B71C1C", height=60).pack(side="bottom", pady=40, padx=20, fill="x")
        ctk.CTkLabel(self.sidebar, text=AUTHOR, font=("Microsoft YaHei UI", 16), text_color="gray").pack(side="bottom",
                                                                                                         pady=10)

    def create_nav_btn(self, text, cmd):
        btn = ctk.CTkButton(self.sidebar, text=text, command=cmd, font=self.font_btn, height=70, fg_color="transparent",
                            border_width=2, hover_color="#2B2B2B", anchor="w")
        btn.pack(pady=12, padx=20, fill="x")

    def setup_main_area(self):
        self.main_frame = ctk.CTkFrame(self, corner_radius=0, fg_color="transparent")
        self.main_frame.grid(row=0, column=1, sticky="nsew", padx=30, pady=30)
        self.main_frame.grid_rowconfigure(0, weight=1)
        self.main_frame.grid_columnconfigure(0, weight=1)

    def clear_main(self):
        for widget in self.main_frame.winfo_children(): widget.destroy()

    def create_big_treeview(self, parent, columns, widths, height=60, style_name="Big.Treeview"):
        style = ttk.Style()
        style.theme_use("clam")
        # 针对每个Treeview使用独立的样式名，防止互相干扰
        style.configure(style_name, background="#2b2b2b", foreground="white", fieldbackground="#2b2b2b",
                        font=self.font_table, rowheight=height)
        style.configure(f"{style_name}.Heading", background="#1f6aa5", foreground="white",
                        font=("Microsoft YaHei UI", 22, "bold"))
        tree = ttk.Treeview(parent, columns=columns, show="headings", style=style_name)
        for i, col in enumerate(columns):
            tree.heading(col, text=col)
            tree.column(col, width=widths[i], anchor="center")
        scrollbar = ctk.CTkScrollbar(parent, command=tree.yview, width=20)
        tree.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        tree.pack(fill="both", expand=True)
        return tree

    # ========== 1. 工具目录 ==========
    def show_directory_frame(self):
        self.clear_main()
        top_bar = ctk.CTkFrame(self.main_frame, height=120)
        top_bar.pack(fill="x", pady=(0, 20))

        ctk.CTkLabel(top_bar, text="工具目录", font=self.font_title).pack(side="left", padx=30, pady=30)

        self.dir_search = ctk.CTkEntry(top_bar, placeholder_text="搜索...", width=200, font=self.font_text, height=60)
        self.dir_search.pack(side="left", padx=15)

        cats = ["全部"] + self.db.get_all_categories()
        self.dir_cat_combo = ctk.CTkComboBox(top_bar, values=cats, font=self.font_text, width=140, height=60)
        self.dir_cat_combo.set("全部")
        self.dir_cat_combo.pack(side="left", padx=10)

        ctk.CTkButton(top_bar, text="查询", command=self.refresh_directory, font=self.font_btn, height=60,
                      width=100).pack(side="left", padx=10)

        self.show_purchase_price = ctk.BooleanVar(value=False)
        self.price_switch = ctk.CTkSwitch(top_bar, text="😊", variable=self.show_purchase_price,
                                          command=self.check_password_and_toggle, font=("Microsoft YaHei UI", 40),
                                          progress_color="#D84315", switch_width=60, switch_height=30)
        self.price_switch.pack(side="left", padx=20)

        ctk.CTkButton(top_bar, text="+ 新增", command=lambda: self.open_product_window(None), font=self.font_btn,
                      height=60, width=120, fg_color="#2E7D32").pack(side="right", padx=30)
        ctk.CTkButton(top_bar, text="✏️ 编辑", command=self.edit_selected_product, font=self.font_btn, height=60,
                      width=120, fg_color="#F9A825", text_color="black").pack(side="right", padx=10)

        self.dir_table_frame = ctk.CTkFrame(self.main_frame)
        self.dir_table_frame.pack(fill="both", expand=True)

        cols = ("ID", "分类", "名称", "型号/规格", "数量", "单位", "零售价", "供货商")
        widths = [60, 150, 250, 250, 100, 80, 150, 300]
        self.dir_tree = self.create_big_treeview(self.dir_table_frame, cols, widths, height=200,
                                                 style_name="Dir.Treeview")
        self.dir_tree.bind("<Double-1>", lambda e: self.edit_selected_product())

        self.refresh_directory()

    def check_password_and_toggle(self):
        if self.show_purchase_price.get():
            pwd = ctk.CTkInputDialog(text="请输入管理员密码:", title="安全验证").get_input()
            if pwd == ADMIN_PASSWORD:
                self.refresh_directory()
            else:
                self.show_purchase_price.set(False)
                if pwd is not None: messagebox.showerror("错误", "密码错误")
        else:
            self.refresh_directory()

    def refresh_directory(self):
        for widget in self.dir_tree.get_children(): self.dir_tree.delete(widget)
        is_purchase = self.show_purchase_price.get()

        # 动态修改列名
        price_col_name = "进货价" if is_purchase else "零售价"
        self.dir_tree.heading(price_col_name, text=price_col_name)

        keyword = self.dir_search.get() if hasattr(self, 'dir_search') else ""
        cat = self.dir_cat_combo.get() if hasattr(self, 'dir_cat_combo') else "全部"

        data = self.db.fetch_inventory(keyword, cat)
        for item in data:
            price_val = item[6] if is_purchase else item[7]
            display_val = (item[0], item[1], item[2], item[3], item[4], item[5], f"¥{price_val}", item[8] or "")
            self.dir_tree.insert("", "end", values=display_val)

    def edit_selected_product(self):
        selected = self.dir_tree.selection()
        if not selected: return messagebox.showwarning("提示", "请先选择一行工具")
        product_data = self.db.get_product_by_id(self.dir_tree.item(selected[0], "values")[0])
        self.open_product_window(product_data)

    def open_product_window(self, product_data=None):
        is_edit = product_data is not None
        title = "编辑工具" if is_edit else "新增工具"
        win = ctk.CTkToplevel(self)
        win.title(title)
        win.geometry("500x650")
        win.resizable(True, True)
        win.attributes("-topmost", True)

        ctk.CTkLabel(win, text=title, font=self.font_header).pack(pady=(15, 10))
        btn_frame = ctk.CTkFrame(win, fg_color="transparent")
        btn_frame.pack(side="bottom", fill="x", pady=20, padx=40)

        defaults = product_data if is_edit else ["", "", "", "", 0, "", 0.0, 0.0, ""]
        entries = {}

        def save():
            try:
                name = entries["name"].get()
                if not name: return messagebox.showerror("错误", "名称必填")
                qty = int(entries["qty"].get() or 0)
                p_price = float(entries["p_price"].get() or 0)
                r_price = float(entries["r_price"].get() or 0)
                if is_edit:
                    self.db.update_product_info(defaults[0], entries["category"].get(), name, entries["model"].get(),
                                                qty, entries["unit"].get(), p_price, r_price, entries["note"].get())
                    messagebox.showinfo("成功", "工具信息已更新")
                else:
                    self.db.add_product(entries["category"].get(), name, entries["model"].get(), qty,
                                        entries["unit"].get(), p_price, r_price, entries["note"].get())
                    messagebox.showinfo("成功", "录入成功")
                win.destroy();
                self.refresh_directory()
            except ValueError:
                messagebox.showerror("错误", "数量和价格必须是数字")

        ctk.CTkButton(btn_frame, text="💾  确认", command=save, font=("Microsoft YaHei UI", 24, "bold"), height=50,
                      fg_color="#2E7D32", hover_color="#1B5E20", corner_radius=25).pack(fill="x")

        scroll_frame = ctk.CTkScrollableFrame(win, fg_color="transparent")
        scroll_frame.pack(fill="both", expand=True, padx=20, pady=5)
        form_inner = ctk.CTkFrame(scroll_frame, fg_color="transparent")
        form_inner.pack(padx=10, fill="x")

        fields = [
            ("分类", "category", defaults[1]),
            ("工具名称", "name", defaults[2]),
            ("型号/规格", "model", defaults[3]),
            ("数量", "qty", defaults[4]),
            ("单位", "unit", defaults[5]),
            ("进货价 (¥)", "p_price", defaults[6]),
            ("零售价 (¥)", "r_price", defaults[7]),
            ("供货商", "note", defaults[8])
        ]

        for lbl_text, key, val in fields:
            ctk.CTkLabel(form_inner, text=lbl_text, font=("Microsoft YaHei UI", 18)).pack(anchor="w", pady=(5, 0))
            e = ctk.CTkEntry(form_inner, font=("Microsoft YaHei UI", 18), height=40)
            e.insert(0, str(val))
            e.pack(fill="x", pady=(0, 5))
            entries[key] = e

    # ========== 2. 入库 / 出库 ==========
    def show_operation_frame(self):
        self.clear_main()
        grid = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        grid.pack(fill="both", expand=True)
        grid.grid_columnconfigure(0, weight=3);
        grid.grid_columnconfigure(1, weight=2);
        grid.grid_rowconfigure(0, weight=1)

        left = ctk.CTkFrame(grid);
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        ctk.CTkLabel(left, text="1. 搜索并选择工具", font=self.font_header).pack(pady=20)
        sb = ctk.CTkFrame(left, fg_color="transparent");
        sb.pack(fill="x", padx=20)
        self.op_search_entry = ctk.CTkEntry(sb, placeholder_text="输入名称...", font=self.font_text, height=60)
        self.op_search_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self.op_search_entry.bind("<Return>", lambda e: self.perform_op_search())
        ctk.CTkButton(sb, text="搜索", command=self.perform_op_search, font=self.font_btn, height=60, width=120).pack(
            side="right")

        self.op_tree = self.create_big_treeview(ctk.CTkFrame(left), ("ID", "名称", "型号", "当前库存"),
                                                [50, 200, 200, 100], height=60, style_name="Op.Treeview")
        self.op_tree.master.pack(fill="both", expand=True, padx=20, pady=20)
        self.op_tree.bind("<<TreeviewSelect>>", self.on_op_select)

        right = ctk.CTkScrollableFrame(grid);
        right.grid(row=0, column=1, sticky="nsew")
        ctk.CTkLabel(right, text="2. 执行操作", font=self.font_header).pack(pady=20)
        self.selected_info = ctk.CTkLabel(right, text="请在左侧选择工具...", font=("Microsoft YaHei UI", 22),
                                          text_color="gray", wraplength=350)
        self.selected_info.pack(pady=10, padx=20)
        self.selected_id = None

        ctk.CTkLabel(right, text="变动数量:", font=self.font_text).pack(pady=(10, 5), anchor="w", padx=40)
        self.op_qty_entry = ctk.CTkEntry(right, font=("Microsoft YaHei UI", 30), height=50, justify="center")
        self.op_qty_entry.pack(fill="x", padx=40)

        ctk.CTkLabel(right, text="本次单价 (可修改):", font=self.font_text).pack(pady=(10, 5), anchor="w", padx=40)
        self.op_price_entry = ctk.CTkEntry(right, font=("Microsoft YaHei UI", 30), height=50, justify="center")
        self.op_price_entry.pack(fill="x", padx=40)

        ctk.CTkLabel(right, text="供货商 (入库时更新):", font=self.font_text).pack(pady=(10, 5), anchor="w", padx=40)
        self.op_supplier_entry = ctk.CTkEntry(right, font=("Microsoft YaHei UI", 20), height=50)
        self.op_supplier_entry.pack(fill="x", padx=40)

        ctk.CTkLabel(right, text="备注 (客户名/用途):", font=self.font_text).pack(pady=(10, 5), anchor="w", padx=40)
        self.op_note_entry = ctk.CTkEntry(right, font=("Microsoft YaHei UI", 20), height=50)
        self.op_note_entry.pack(fill="x", padx=40)

        btn_box = ctk.CTkFrame(right, fg_color="transparent");
        btn_box.pack(pady=30, fill="x", padx=40)
        ctk.CTkButton(btn_box, text="入库 (+)", command=lambda: self.submit_op("入库"),
                      font=("Microsoft YaHei UI", 26, "bold"), height=60, fg_color="#2E7D32").pack(fill="x", pady=10)
        ctk.CTkButton(btn_box, text="出库 (-)", command=lambda: self.submit_op("出库"),
                      font=("Microsoft YaHei UI", 26, "bold"), height=60, fg_color="#C62828").pack(fill="x", pady=10)

    def perform_op_search(self):
        for row in self.op_tree.get_children(): self.op_tree.delete(row)
        for item in self.db.fetch_inventory(self.op_search_entry.get()):
            self.op_tree.insert("", "end", values=(item[0], item[2], item[3], f"{item[4]} {item[5]}"))

    def on_op_select(self, event):
        sel = self.op_tree.selection()
        if not sel: return
        p = self.db.get_product_by_id(self.op_tree.item(sel[0], "values")[0])
        self.selected_id = p[0]
        self.selected_info.configure(text=f"已选择:\n\n{p[2]}\n{p[3]}\n\n库存: {p[4]} {p[5]}", text_color="white")
        self.op_price_entry.delete(0, "end");
        self.op_price_entry.insert(0, str(p[7]))
        self.op_supplier_entry.delete(0, "end");
        self.op_supplier_entry.insert(0, str(p[8] or ""))
        self.op_note_entry.delete(0, "end")
        self.op_qty_entry.focus_set()

    def submit_op(self, ot):
        if not self.selected_id: return messagebox.showwarning("提示", "请先选择工具")
        try:
            qty, price = int(self.op_qty_entry.get()), float(self.op_price_entry.get())
            op_note = self.op_note_entry.get().strip()
            supplier = self.op_supplier_entry.get().strip()
            if qty <= 0: return messagebox.showerror("错误", "数量必须大于0")
            success, msg = self.db.update_stock(self.selected_id, qty if ot == "入库" else -qty, ot, price, op_note,
                                                supplier)
            if success:
                messagebox.showinfo("成功", f"{ot}成功！"); self.op_qty_entry.delete(0,
                                                                                    "end"); self.op_note_entry.delete(0,
                                                                                                                      "end"); self.perform_op_search(); self.on_op_select(
                    None)
            else:
                messagebox.showerror("错误", msg)
        except ValueError:
            messagebox.showerror("错误", "输入无效")

    # ========== 3. 经营分析 (彻底修复白屏) ==========
    def show_analysis_frame(self):
        self.clear_main()
        ctk.CTkLabel(self.main_frame, text="经营分析", font=self.font_title).pack(pady=20)

        filter_frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        filter_frame.pack(fill="x", padx=20)
        self.analysis_period = ctk.StringVar(value="今日")
        seg_btn = ctk.CTkSegmentedButton(filter_frame, values=["今日", "本月", "本年"], variable=self.analysis_period,
                                         command=self.update_analysis_view, font=self.font_btn, height=40)
        seg_btn.pack(side="left")

        # 使用静态的 Tabview，避免重复摧毁造成白屏Bug
        self.analysis_tv = ctk.CTkTabview(self.main_frame)
        self.analysis_tv.pack(fill="both", expand=True, padx=20, pady=10)
        self.analysis_tv._segmented_button.configure(font=self.font_btn)

        self.tab_daily = self.analysis_tv.add("营收账单")
        self.tab_turnover = self.analysis_tv.add("动销排行榜")

        # 营收卡片初始化
        cards = ctk.CTkFrame(self.tab_daily, fg_color="transparent");
        cards.pack(pady=20, fill="x")
        c1 = ctk.CTkFrame(cards, fg_color="#F9A825", corner_radius=15);
        c1.pack(side="left", expand=True, fill="both", padx=10)
        self.lbl_rev_title = ctk.CTkLabel(c1, text="今日总营收 (销售)", font=("Microsoft YaHei UI", 20),
                                          text_color="black")
        self.lbl_rev_title.pack(pady=5)
        self.lbl_rev_val = ctk.CTkLabel(c1, text="¥ 0.00", font=("Arial", 36, "bold"), text_color="black")
        self.lbl_rev_val.pack(pady=5)

        c2 = ctk.CTkFrame(cards, fg_color="#C62828", corner_radius=15);
        c2.pack(side="left", expand=True, fill="both", padx=10)
        self.lbl_exp_title = ctk.CTkLabel(c2, text="今日总支出 (进货)", font=("Microsoft YaHei UI", 20),
                                          text_color="white")
        self.lbl_exp_title.pack(pady=5)
        self.lbl_exp_val = ctk.CTkLabel(c2, text="¥ 0.00", font=("Arial", 36, "bold"), text_color="white")
        self.lbl_exp_val.pack(pady=5)

        c3 = ctk.CTkFrame(cards, fg_color="#2E7D32", corner_radius=15);
        c3.pack(side="left", expand=True, fill="both", padx=10)
        self.lbl_pro_title = ctk.CTkLabel(c3, text="今日毛利润", font=("Microsoft YaHei UI", 20), text_color="white")
        self.lbl_pro_title.pack(pady=5)
        self.lbl_pro_val = ctk.CTkLabel(c3, text="¥ 0.00", font=("Arial", 36, "bold"), text_color="white")
        self.lbl_pro_val.pack(pady=5)

        self.daily_tree = self.create_big_treeview(self.tab_daily,
                                                   ("类型", "工具名称", "型号", "数量", "单价", "总额", "利润", "时间",
                                                    "备注"), [80, 200, 200, 80, 100, 120, 100, 180, 150], height=60,
                                                   style_name="Daily.Treeview")

        ctk.CTkLabel(self.tab_turnover, text="商品累计利润排行", font=self.font_header).pack(pady=20)
        self.turn_tree = self.create_big_treeview(self.tab_turnover, ("排名", "名称", "型号", "销量", "营收", "利润"),
                                                  [80, 250, 250, 150, 200, 200], height=70, style_name="Turn.Treeview")

        self.update_analysis_view("今日")

    def update_analysis_view(self, period_label):
        period_map = {"今日": "day", "本月": "month", "本年": "year"}
        period = period_map.get(period_label, "day")

        income, expenditure, profit, logs = self.db.get_period_analysis(period)

        self.lbl_rev_title.configure(text=f"{period_label}总营收 (销售)")
        self.lbl_rev_val.configure(text=f"¥ {income:.2f}")
        self.lbl_exp_title.configure(text=f"{period_label}总支出 (进货)")
        self.lbl_exp_val.configure(text=f"¥ {expenditure:.2f}")
        self.lbl_pro_title.configure(text=f"{period_label}毛利润")
        self.lbl_pro_val.configure(text=f"¥ {profit:.2f}")

        for widget in self.daily_tree.get_children(): self.daily_tree.delete(widget)
        for r in logs:
            profit_str = f"¥{r[9]:.2f}" if r[9] else "-"
            self.daily_tree.insert("", "end",
                                   values=(r[0], r[1], r[2], r[3], f"¥{r[4]:.2f}", f"¥{r[5]:.2f}", profit_str, r[7],
                                           r[8] or ""))

        for widget in self.turn_tree.get_children(): self.turn_tree.delete(widget)
        for i, r in enumerate(self.db.get_turnover_stats()):
            self.turn_tree.insert("", "end", values=(i + 1, r[0], r[1], r[2], f"¥{r[3]:.2f}", f"¥{r[4]:.2f}"))

    # ========== 4. 数据报表 (新增：双击可修改) ==========
    def show_report_frame(self):
        self.clear_main()
        ctk.CTkLabel(self.main_frame, text="数据中心", font=self.font_title).pack(pady=20)

        bf = ctk.CTkFrame(self.main_frame, fg_color="transparent");
        bf.pack(pady=10)
        ctk.CTkButton(bf, text="备份全部数据", command=self.backup_all_data, font=self.font_btn, height=70, width=350,
                      fg_color="#00695C").pack(side="left", padx=30)
        ctk.CTkButton(bf, text="恢复全部数据", command=self.restore_all_data, font=self.font_btn, height=70, width=350,
                      fg_color="#455A64").pack(side="left", padx=30)

        filter_frame = ctk.CTkFrame(self.main_frame)
        filter_frame.pack(fill="x", padx=20, pady=10)
        ctk.CTkLabel(filter_frame, text="日期范围:", font=self.font_text).pack(side="left", padx=10)

        # 使用 DateEntry (日历控件)，带中文
        self.log_start_date = DateEntry(filter_frame, width=12, background='darkblue', foreground='white',
                                        borderwidth=2, date_pattern='yyyy-mm-dd', font=("Arial", 14), locale='zh_CN')
        self.log_start_date.pack(side="left", padx=5)

        ctk.CTkLabel(filter_frame, text="-", font=self.font_text).pack(side="left")

        self.log_end_date = DateEntry(filter_frame, width=12, background='darkblue', foreground='white', borderwidth=2,
                                      date_pattern='yyyy-mm-dd', font=("Arial", 14), locale='zh_CN')
        self.log_end_date.pack(side="left", padx=5)

        ctk.CTkLabel(filter_frame, text="产品搜索:", font=self.font_text).pack(side="left", padx=(20, 10))
        self.log_search_key = ctk.CTkEntry(filter_frame, placeholder_text="名称/型号", width=150)
        self.log_search_key.pack(side="left", padx=5)

        ctk.CTkButton(filter_frame, text="🔍 查询", command=self.search_logs, width=80).pack(side="left", padx=20)
        ctk.CTkButton(filter_frame, text="重置", command=self.reset_log_search, width=60, fg_color="gray").pack(
            side="left", padx=10)
        ctk.CTkButton(filter_frame, text="导出查询结果", command=self.export_filtered_log, width=120,
                      fg_color="#00695C").pack(side="right", padx=20)

        ctk.CTkLabel(self.main_frame, text="流水明细 (双击任意一行可修改数据):", font=self.font_header).pack(
            pady=(10, 5), anchor="w", padx=30)

        self.log_tree_frame = ctk.CTkFrame(self.main_frame)
        self.log_tree_frame.pack(fill="both", expand=True, padx=20, pady=(0, 20))

        cols = ("ID", "时间", "类型", "名称", "型号", "变动", "单价", "总额", "备注")
        widths = [50, 180, 80, 150, 150, 80, 100, 100, 150]
        self.log_tree = self.create_big_treeview(self.log_tree_frame, cols, widths, height=60,
                                                 style_name="Report.Treeview")

        # 绑定双击事件修改报表数据
        self.log_tree.bind("<Double-1>", self.edit_log_entry)

        self.refresh_log_table()

    def edit_log_entry(self, event=None):
        """双击修改或删除报表流水功能"""
        selected = self.log_tree.selection()
        if not selected: return
        vals = self.log_tree.item(selected[0], "values")
        log_id = vals[0]

        # 查数据库
        self.db.cursor.execute("SELECT * FROM logs WHERE id=?", (log_id,))
        log = self.db.cursor.fetchone()
        if not log: return

        # log: 0:id, 1:action, 2:name, 3:model, 4:change_qty, 5:price, 6:cost, 7:total, 8:stock, 9:time, 10:op, 11:note
        win = ctk.CTkToplevel(self)
        win.title("修改或删除流水记录")
        win.geometry("550x550")
        win.attributes("-topmost", True)

        ctk.CTkLabel(win, text="修改或删除流水记录", font=self.font_header).pack(pady=20)
        ctk.CTkLabel(win, text=f"单号: {log[0]} | 类型: {log[1]}", font=self.font_text).pack()
        ctk.CTkLabel(win, text=f"工具: {log[2]} {log[3]}", font=self.font_text).pack(pady=10)

        form = ctk.CTkFrame(win, fg_color="transparent")
        form.pack(padx=40, fill="x", pady=10)

        ctk.CTkLabel(form, text="修改数量 (系统会自动补齐库存差额):", font=("Microsoft YaHei UI", 16)).pack(anchor="w")
        qty_entry = ctk.CTkEntry(form, font=self.font_text, height=45)
        qty_entry.insert(0, str(log[4]))
        qty_entry.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(form, text="修改单价 (¥):", font=("Microsoft YaHei UI", 16)).pack(anchor="w")
        price_entry = ctk.CTkEntry(form, font=self.font_text, height=45)
        price_entry.insert(0, str(log[5]))
        price_entry.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(form, text="修改备注:", font=("Microsoft YaHei UI", 16)).pack(anchor="w")
        note_entry = ctk.CTkEntry(form, font=self.font_text, height=45)
        note_entry.insert(0, str(log[11] if log[11] else ""))
        note_entry.pack(fill="x", pady=(0, 10))

        def save_changes():
            try:
                new_qty = int(qty_entry.get())
                new_price = float(price_entry.get())
                new_note = note_entry.get()

                if new_qty < 0: return messagebox.showerror("错误", "数量不能为负")

                qty_diff = new_qty - log[4]
                new_total = new_qty * new_price

                # 如果修改了数量，需要同步校准工具库存
                if qty_diff != 0:
                    self.db.cursor.execute("SELECT id, quantity FROM products WHERE name=? AND model=?",
                                           (log[2], log[3]))
                    prod = self.db.cursor.fetchone()
                    if prod:
                        prod_id, current_stock = prod
                        # 入库：原本加5个，现在改加7个 -> 差异+2，库存+2
                        # 出库：原本减5个，现在改减7个 -> 差异+2，库存-2
                        stock_adjustment = qty_diff if log[1] == "入库" else -qty_diff
                        new_stock = current_stock + stock_adjustment

                        if new_stock < 0:
                            return messagebox.showerror("错误", "修改后将导致产品库存小于0，操作被拒绝！")

                        self.db.cursor.execute("UPDATE products SET quantity=? WHERE id=?", (new_stock, prod_id))

                self.db.cursor.execute('''
                                       UPDATE logs
                                       SET change_qty=?,
                                           unit_price=?,
                                           total_money=?,
                                           note=?
                                       WHERE id = ?
                                       ''', (new_qty, new_price, new_total, new_note, log_id))

                self.db.conn.commit()
                messagebox.showinfo("成功", "流水修改成功，库存已同步校准！")
                win.destroy()
                self.search_logs()  # 刷新列表
            except ValueError:
                messagebox.showerror("错误", "数量必须为整数，单价必须为数字")

        def delete_log():
            if not messagebox.askyesno("删除确认",
                                       "确定要永久删除这条流水记录吗？\n\n删除后，系统会自动回退该记录对应的库存变化（即撤销这次操作）。"):
                return

            try:
                # 1. 尝试回退库存
                self.db.cursor.execute("SELECT id, quantity FROM products WHERE name=? AND model=?", (log[2], log[3]))
                prod = self.db.cursor.fetchone()
                if prod:
                    prod_id, current_stock = prod
                    # 如果删除的是入库记录，意味着库存要减少；如果是出库记录，意味着库存要增加
                    stock_adjustment = -log[4] if log[1] == "入库" else log[4]
                    new_stock = current_stock + stock_adjustment

                    if new_stock < 0:
                        messagebox.showerror("错误", "删除此记录并回退库存后，将导致该产品库存小于0，操作被拒绝！")
                        return

                    self.db.cursor.execute("UPDATE products SET quantity=? WHERE id=?", (new_stock, prod_id))

                # 2. 删除流水记录
                self.db.cursor.execute("DELETE FROM logs WHERE id=?", (log_id,))
                self.db.conn.commit()

                messagebox.showinfo("成功", "流水记录已删除，库存已安全回退！")
                win.destroy()
                self.search_logs()  # 刷新列表
            except Exception as e:
                messagebox.showerror("错误", f"删除失败: {e}")

        # 按钮布局区
        btn_frame = ctk.CTkFrame(win, fg_color="transparent")
        btn_frame.pack(pady=20, fill="x", padx=40)

        ctk.CTkButton(btn_frame, text="💾 保存修改", command=save_changes, font=("Microsoft YaHei UI", 20, "bold"),
                      height=50).pack(side="left", expand=True, padx=5)
        ctk.CTkButton(btn_frame, text="🗑️ 删除记录", command=delete_log, font=("Microsoft YaHei UI", 20, "bold"),
                      height=50, fg_color="#C62828", hover_color="#B71C1C").pack(side="right", expand=True, padx=5)

    def search_logs(self):
        # 从日历控件获取文本格式
        start = self.log_start_date.get()
        end = self.log_end_date.get()
        key = self.log_search_key.get()
        self.refresh_log_table(start, end, key)

    def reset_log_search(self):
        today = datetime.date.today()
        self.log_start_date.set_date(today)
        self.log_end_date.set_date(today)
        self.log_search_key.delete(0, "end")
        self.refresh_log_table()

    def refresh_log_table(self, start="", end="", key=""):
        for widget in self.log_tree.get_children(): self.log_tree.delete(widget)
        data = self.db.fetch_filtered_logs(start, end, key)
        for r in data:
            self.log_tree.insert("", "end", values=(r[0], r[1], r[2], r[3], r[4], r[5], f"¥{r[6]:.2f}", f"¥{r[7]:.2f}",
                                                    r[8] or ""))

    def backup_all_data(self):
        try:
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            default_filename = f"峻星备份_{timestamp}.db"
            target_path = filedialog.asksaveasfilename(defaultextension=".db", filetypes=[("SQLite Database", "*.db")],
                                                       initialfile=default_filename, title="备份全部数据")
            if target_path:
                success, msg = self.db.backup_database(target_path)
                if success:
                    messagebox.showinfo("成功", f"数据已备份至：\n{target_path}")
                else:
                    messagebox.showerror("失败", f"备份失败：{msg}")
        except Exception as e:
            messagebox.showerror("错误", str(e))

    def restore_all_data(self):
        source_path = filedialog.askopenfilename(filetypes=[("SQLite Database", "*.db")], title="选择要恢复的备份文件")
        if not source_path: return
        if not messagebox.askyesno("严重警告",
                                   "【恢复数据】将会完全覆盖当前的所有数据！\n此操作不可撤销。\n\n确定要继续吗？"): return
        try:
            self.db.close()
            shutil.copy(source_path, DB_NAME)
            self.db = DatabaseManager()
            self.refresh_log_table()
            messagebox.showinfo("成功", "数据已成功恢复！")
        except Exception as e:
            messagebox.showerror("恢复失败", f"错误详情：{e}\n\n建议重启软件。")
            self.db = DatabaseManager()

    def export_filtered_log(self):
        start = self.log_start_date.get()
        end = self.log_end_date.get()
        key = self.log_search_key.get()
        func = lambda: self.db.export_logs(start, end, key)
        self._export(func, f"流水记录_{start}至{end}")

    def _export(self, func, n):
        path = filedialog.asksaveasfilename(defaultextension=".xlsx", filetypes=[("Excel", "*.xlsx")],
                                            initialfile=f"峻星机电_{n}_{datetime.date.today()}")
        if path:
            try:
                func().to_excel(path, index=False); messagebox.showinfo("成功", "保存成功")
            except Exception as e:
                messagebox.showerror("错误", str(e))


if __name__ == "__main__":
    app = App()
    app.mainloop()