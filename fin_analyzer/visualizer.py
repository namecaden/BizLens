import pandas as pd
import matplotlib.pyplot as plt

# 设置中文显示 (根据系统可能需要调整字体)
plt.rcParams['font.sans-serif'] = ['SimHei', 'Arial'] 
plt.rcParams['axes.unicode_minus'] = False

class ChartGenerator:
    def __init__(self, dataframe):
        self.df = dataframe
        self.time_col = self.df.columns[0]

    def generate_chart(self, y_columns, chart_types=None, title="Financial Data Analysis", output_file="chart.png"):
        """
        :param y_columns: 需要绘图的列名列表 ['Revenue', 'Profit']
        :param chart_types: 对应的图表类型列表 ['bar', 'line']。如果为None，默认全部line
        :param output_file: 保存图片路径
        """
        if chart_types is None:
            chart_types = ['line'] * len(y_columns)
            
        fig, ax1 = plt.subplots(figsize=(12, 6))
        
        # 简单处理：如果有多种类型且包含bar和line，通常bar用主轴，line用次轴
        # 这里为了演示通用性，第一条数据用左轴，后续如果指定secondary则用右轴
        
        # 统一把时间转字符串以便绘图x轴均匀
        x_data = self.df[self.time_col].astype(str)
        
        ax2 = None
        
        for i, (col, c_type) in enumerate(zip(y_columns, chart_types)):
            # 简单的叠加逻辑：第一个用左轴，后面的如果类型不同或者是想叠加，这里演示简单的双轴逻辑
            # 如果是柱状图通常放底层
            
            current_ax = ax1
            if i > 0 and c_type != chart_types[0]:
                if ax2 is None:
                    ax2 = ax1.twinx()
                current_ax = ax2
            
            if c_type == 'bar':
                current_ax.bar(x_data, self.df[col], alpha=0.6, label=col)
            else:
                current_ax.plot(x_data, self.df[col], marker='o', label=col, linewidth=2)
                
            # 处理Label，避免重复
            current_ax.set_ylabel(col)

        # 合并图例
        lines, labels = ax1.get_legend_handles_labels()
        if ax2:
            lines2, labels2 = ax2.get_legend_handles_labels()
            lines += lines2
            labels += labels2
        
        ax1.legend(lines, labels, loc='upper left')
        
        plt.title(title)
        plt.xticks(rotation=45)
        plt.tight_layout()
        plt.savefig(output_file)
        print(f"Chart saved to {output_file}")
        plt.show()