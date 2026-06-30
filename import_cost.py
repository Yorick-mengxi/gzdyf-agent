"""
从Excel财务报表导入成本数据到 t_cost 表
数据来源: 26.1月~26.5月 实体店财务报表
"""
import openpyxl
import pymysql
import os
import re

UPLOAD_DIR = '/root/uploads'
FILES = {
    1: '1782801732228996804-26.1月-实体.xlsx',
    2: '1782801732844664315-26.2月-实体.xlsx',
    3: '1782801733760341326-26.3月-实体.xlsx',
    4: None,  # 4月用腾讯文档已有的
    5: None,  # 5月用腾讯文档已有的
}

# Excel列映射: 字段名 -> Excel列号(1-based)
# Row 4是表头，Row 5是本期/累计标识，数据从Row 6开始
COL_MAP = {
    # (excel_col, field_current, field_cumulative)
    32: ('rent', 'rent_cum'),           # 租金
    34: ('rent_tax', 'rent_tax_cum'),   # 租赁税
    36: ('utilities', 'utilities_cum'), # 水电
    38: ('property_fee', 'property_fee_cum'), # 物业费
    40: ('office_fee', 'office_fee_cum'), # 办公费
    42: ('insurance', 'insurance_cum'),  # 保险费
    44: ('o2o_fee', 'o2o_fee_cum'),     # O2O费用
    46: ('finance_fee', 'finance_fee_cum'), # 财务费用
    48: ('labor', 'labor_cum'),          # 人工成本
    50: ('sales_tax', 'sales_tax_cum'), # 税费
    52: ('union_fee', 'union_fee_cum'), # 工会费
    54: ('commercial_insurance', 'commercial_insurance_cum'), # 商保
    56: ('other_fee', 'other_fee_cum'), # 其他费用
    58: ('total_fee', 'total_fee_cum'), # 费用合计
    63: ('labor_admin', 'labor_admin_cum'), # 人工职能
    65: ('income_tax', 'income_tax_cum'), # 所得税
    67: ('marketing_fee', 'marketing_fee_cum'), # 营销费
    69: ('other_amortization', 'other_amortization_cum'), # 其他摊销
    71: ('total_amortization', 'total_amortization_cum'), # 摊销合计
}

def parse_excel(filepath, year, month):
    """解析单个Excel文件，返回门店费用列表"""
    wb = openpyxl.load_workbook(filepath, data_only=True)
    ws = wb.active
    
    rows = []
    for r in range(6, ws.max_row + 1):
        busno = ws.cell(row=r, column=1).value  # 海典编码
        orgname = ws.cell(row=r, column=4).value  # 店名
        area = ws.cell(row=r, column=3).value  # 区域
        
        if not busno or not orgname:
            continue
        
        # 跳过汇总行
        orgname_str = str(orgname).strip()
        if orgname_str in ['合计', '总计', ''] or '合计' in orgname_str:
            continue
        
        record = {
            'busno': str(int(busno)) if isinstance(busno, float) else str(busno),
            'orgname': orgname_str,
            'are_name1': str(area).strip() if area else '',
            'year': year,
            'month': month,
        }
        
        # 提取费用字段
        for col, (cur_field, cum_field) in COL_MAP.items():
            cur_val = ws.cell(row=r, column=col).value
            cum_val = ws.cell(row=r, column=col + 1).value  # 累计在下一列
            
            record[cur_field] = float(cur_val) if cur_val else 0
            record[cum_field] = float(cum_val) if cum_val else 0
        
        rows.append(record)
    
    wb.close()
    return rows


def main():
    conn = pymysql.connect(
        host='gz-cdb-eguvj0f9.sql.tencentcdb.com',
        port=26565, user='root', password='GzReacera@79',
        database='gzdyf', connect_timeout=10, charset='utf8mb4'
    )
    cursor = conn.cursor()
    
    total = 0
    
    # 导入1-3月（从Excel文件）
    for month_num in [1, 2, 3]:
        fname = FILES[month_num]
        path = os.path.join(UPLOAD_DIR, fname)
        print(f'📥 导入 {month_num}月: {fname}')
        
        rows = parse_excel(path, 2026, month_num)
        print(f'   解析到 {len(rows)} 条门店记录')
        
        for row in rows:
            fields = list(row.keys())
            placeholders = ', '.join([f'%({f})s' for f in fields])
            cols = ', '.join([f'`{f}`' for f in fields])
            sql = f'INSERT INTO t_cost ({cols}) VALUES ({placeholders}) ON DUPLICATE KEY UPDATE '
            sql += ', '.join([f'`{f}` = VALUES(`{f}`)' for f in fields if f not in ('busno','year','month')])
            
            try:
                cursor.execute(sql, row)
            except Exception as e:
                print(f'   ⚠️ 插入失败 {row["busno"]} {row["orgname"]}: {e}')
        
        conn.commit()
        total += len(rows)
        print(f'   ✅ 已写入')
    
    # 导入4-5月（从腾讯文档 - 之前已有，这里从备份恢复并更新格式）
    print('\n📥 处理4-5月（从备份恢复）...')
    cursor.execute('''
        INSERT INTO t_cost (busno, orgname, are_name1, are_name2, year, month,
            rent, rent_tax, utilities, property_fee, office_fee, insurance,
            o2o_fee, finance_fee, labor, sales_tax, union_fee, 
            commercial_insurance, other_fee, total_fee,
            other_amortization, total_amortization)
        SELECT busno, orgname, are_name1, are_name2, year, month,
            rent, rent_tax, utilities, property_fee, office_fee, insurance,
            o2o_fee, finance_fee, labor, sales_tax, union_fee,
            commercial_insurance, other_fee, total_fee,
            other_amortization, total_amortization
        FROM t_cost_backup
        WHERE year = 2026 AND month IN (4, 5)
        ON DUPLICATE KEY UPDATE
            rent = VALUES(rent),
            labor = VALUES(labor),
            total_fee = VALUES(total_fee)
    ''')
    conn.commit()
    restored = cursor.rowcount
    print(f'   从备份恢复了 {restored} 条')
    total += restored
    
    # 验证
    print(f'\n{"="*50}')
    print(f'📊 导入完成，共 {total} 条记录')
    
    cursor.execute('SELECT year, month, COUNT(*) FROM t_cost GROUP BY year, month ORDER BY year, month')
    for row in cursor.fetchall():
        print(f'   {row[0]}年{row[1]}月: {row[2]} 家门店')
    
    cursor.execute('SELECT COUNT(DISTINCT busno) FROM t_cost')
    print(f'   覆盖门店数: {cursor.fetchone()[0]}')
    
    # 测试查询
    print(f'\n🧪 测试: 1月费用TOP5门店')
    cursor.execute('''
        SELECT orgname, are_name1, total_fee, labor, rent
        FROM t_cost WHERE year=2026 AND month=1
        ORDER BY total_fee DESC LIMIT 5
    ''')
    for row in cursor.fetchall():
        print(f'   {row[0]} ({row[1]}): 总费用¥{row[2]:,.0f}, 人工¥{row[3]:,.0f}, 租金¥{row[4]:,.0f}')
    
    cursor.close()
    conn.close()
    print('\n🎉 全部完成！')

if __name__ == '__main__':
    main()
