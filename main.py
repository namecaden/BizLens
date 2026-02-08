import pandas as pd
import os
from fin_analyzer import DataExtractor, DataProcessor, ChartGenerator

def create_mock_data():
    """生成模拟的财务报表Excel文件用于测试"""
    os.makedirs('data_source', exist_ok=True)
    
    # 模拟数据：时间, 营收, 净利
    # 需要满足 TTM 计算逻辑：需要有 上年年报(12月) 和 上年同期(6月)
    
    # File 1: 2023 Semi-Annual (2023-06-30)
    data1 = {
        0: ['Revenue', 'NetProfit'],
        1: [5000, 1000] # Value
    }
    pd.DataFrame(data1).to_excel('data_source/report_2023-06-30.xlsx', index=False, header=False)
    
    # File 2: 2023 Annual (2023-12-31)
    data2 = {
        0: ['Revenue', 'NetProfit'],
        1: [12000, 2500]
    }
    pd.DataFrame(data2).to_excel('data_source/report_2023-12-31.xlsx', index=False, header=False)
    
    # File 3: 2024 Semi-Annual (2024-06-30)
    data3 = {
        0: ['Revenue', 'NetProfit'],
        1: [6000, 1200]
    }
    pd.DataFrame(data3).to_excel('data_source/report_2024-06-30.xlsx', index=False, header=False)

    print("Mock data created in 'data_source/' folder.")
    return ['data_source/report_2023-06-30.xlsx', 
            'data_source/report_2023-12-31.xlsx', 
            'data_source/report_2024-06-30.xlsx']

def main():
    # 0. 准备数据
    files = create_mock_data()
    
    # ---------------------------
    # 模块一：数据提取
    # ---------------------------
    print("\n--- Step 1: Extraction ---")
    extractor = DataExtractor()
    # 这里的模拟数据是 'vertical' 方向 (Key在第一列)
    extractor.extract_data(
        file_list=files, 
        orientation='vertical', 
        keywords=['Revenue', 'NetProfit'], 
        output_file='merged_finance_data.xlsx'
    )
    
    # ---------------------------
    # 模块二：数据处理
    # ---------------------------
    print("\n--- Step 2: Processing ---")
    processor = DataProcessor('merged_finance_data.xlsx')
    
    # 1. 筛选：比如只看周五发布的数据（模拟数据都是周五或周末，演示API调用）
    # processor.filter_by_weekday([0, 1, 2, 3, 4]) 
    
    # 2. 计算滚动数据 (TTM)
    # 逻辑验证：
    # 2024-06 Revenue TTM 应为: 
    # 2023-12(12000) - 2023-06(5000) + 2024-06(6000) = 13000
    df_processed = processor.calculate_rolling_ttm('Revenue')
    print("Processed Data with TTM:")
    print(df_processed[['Date', 'Revenue', 'Revenue_TTM']])
    
    # ---------------------------
    # 模块三：图表生成
    # ---------------------------
    print("\n--- Step 3: Visualization ---")
    # 我们画 原始营收(Bar) 和 TTM营收(Line)
    viz = ChartGenerator(df_processed)
    
    viz.generate_chart(
        y_columns=['Revenue', 'Revenue_TTM'], 
        chart_types=['bar', 'line'],
        title="Revenue Analysis (Original vs TTM)",
        output_file="revenue_analysis.png"
    )

if __name__ == "__main__":
    main()