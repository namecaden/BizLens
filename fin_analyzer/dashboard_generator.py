"""
仪表盘生成器
生成交互式 HTML 仪表盘，支持点击跳转到对应图表
"""
import os
import base64
from typing import List, Dict
from datetime import datetime


class DashboardGenerator:
    """交互式仪表盘生成器"""

    CHART_INFO = {
        '01_revenue_cashflow.png': {
            'title': '营收与现金流',
            'description': '营业总收入与经营现金流TTM对比',
            'category': 'cashflow'
        },
        '02_profit_cash.png': {
            'title': '利润与现金',
            'description': '净利润与现金净增加额TTM对比',
            'category': 'cashflow'
        },
        '03_market_performance.png': {
            'title': '市值与业绩',
            'description': '市值与营收TTM走势对比',
            'category': 'overview'
        },
        '04_pe_analysis.png': {
            'title': '市盈率分析',
            'description': '市盈率走势与标准差区间',
            'category': 'valuation'
        },
        'ps_analysis.png': {
            'title': '市销率分析',
            'description': '市销率走势与标准差区间',
            'category': 'valuation'
        },
        'cost_analysis.png': {
            'title': '成本分析',
            'description': '营业总收入与成本对比',
            'category': 'profitability'
        },
        'growth_rate.png': {
            'title': '营收增长率',
            'description': '近5年营收增长率及CAGR',
            'category': 'growth'
        },
        'sales_cash_flow.png': {
            'title': '主业现金流',
            'description': '营收与经营活动现金流',
            'category': 'cashflow'
        },
        'balance_sheet_detail.png': {
            'title': '资产负债表详情',
            'description': '最近一期资产负债项目',
            'category': 'balance'
        },
        'balance_sheet_category.png': {
            'title': '资产负债表分类',
            'description': '流动/非流动资产负债分类',
            'category': 'balance'
        }
    }

    CHART_ORDER = [
        '01_revenue_cashflow.png',
        '02_profit_cash.png',
        '03_market_performance.png',
        '04_pe_analysis.png',
        'ps_analysis.png',
        'cost_analysis.png',
        'growth_rate.png',
        'sales_cash_flow.png',
        'balance_sheet_detail.png',
        'balance_sheet_category.png'
    ]

    def __init__(self, output_dir: str):
        self.output_dir = output_dir

    def _image_to_base64(self, image_path: str) -> str:
        try:
            with open(image_path, 'rb') as f:
                return base64.b64encode(f.read()).decode('utf-8')
        except Exception as e:
            print(f"Error converting image to base64: {e}")
            return ""

    def _get_category_name(self, category: str) -> str:
        category_names = {
            'overview': '综合概览',
            'valuation': '估值分析',
            'profitability': '盈利能力',
            'growth': '成长性',
            'cashflow': '现金流',
            'balance': '资产负债'
        }
        return category_names.get(category, '其他')

    def generate_dashboard(self, company_name: str, company_code: str) -> str:
        chart_files = [f for f in os.listdir(self.output_dir) if f.endswith('.png') and f in self.CHART_INFO]

        html_content = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{company_name} ({company_code}) - 财务分析仪表盘</title>
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}

        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 20px;
        }}

        .container {{
            max-width: 1400px;
            margin: 0 auto;
        }}

        .header {{
            background: rgba(255, 255, 255, 0.95);
            border-radius: 16px;
            padding: 30px;
            margin-bottom: 30px;
            box-shadow: 0 10px 40px rgba(0, 0, 0, 0.1);
            text-align: center;
        }}

        .header h1 {{
            font-size: 2.5rem;
            color: #2d3748;
            margin-bottom: 10px;
        }}

        .header .subtitle {{
            color: #718096;
            font-size: 1.1rem;
        }}

        .header .datetime {{
            color: #a0aec0;
            font-size: 0.9rem;
            margin-top: 10px;
        }}

        .charts-section {{
            background: rgba(255, 255, 255, 0.95);
            border-radius: 16px;
            padding: 30px;
            margin-bottom: 30px;
            box-shadow: 0 4px 20px rgba(0, 0, 0, 0.1);
        }}

        .section-title {{
            font-size: 1.5rem;
            color: #2d3748;
            margin-bottom: 20px;
            padding-bottom: 10px;
            border-bottom: 2px solid #e2e8f0;
        }}

        .charts-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
            gap: 25px;
        }}

        .chart-card {{
            background: #f7fafc;
            border-radius: 12px;
            overflow: hidden;
            box-shadow: 0 2px 10px rgba(0, 0, 0, 0.05);
            transition: all 0.3s ease;
            cursor: pointer;
            border: 2px solid transparent;
        }}

        .chart-card:hover {{
            transform: translateY(-3px);
            box-shadow: 0 8px 25px rgba(0, 0, 0, 0.15);
            border-color: #667eea;
        }}

        .chart-preview {{
            height: 200px;
            overflow: hidden;
            background: white;
            display: flex;
            align-items: center;
            justify-content: center;
        }}

        .chart-preview img {{
            width: 100%;
            height: 100%;
            object-fit: cover;
        }}

        .chart-info {{
            padding: 15px;
        }}

        .chart-info h3 {{
            font-size: 1rem;
            color: #2d3748;
            margin-bottom: 5px;
        }}

        .chart-info p {{
            color: #718096;
            font-size: 0.85rem;
            line-height: 1.4;
            margin-bottom: 10px;
        }}

        .category-tag {{
            display: inline-block;
            padding: 3px 10px;
            border-radius: 15px;
            font-size: 0.75rem;
            font-weight: 500;
        }}

        .category-overview {{ background: #ebf8ff; color: #3182ce; }}
        .category-valuation {{ background: #faf5ff; color: #805ad5; }}
        .category-profitability {{ background: #f0fff4; color: #38a169; }}
        .category-growth {{ background: #fffaf0; color: #dd6b20; }}
        .category-cashflow {{ background: #fff5f5; color: #e53e3e; }}
        .category-balance {{ background: #e6fffa; color: #319795; }}

        .modal {{
            display: none;
            position: fixed;
            z-index: 1000;
            left: 0;
            top: 0;
            width: 100%;
            height: 100%;
            background-color: rgba(0, 0, 0, 0.9);
            animation: fadeIn 0.3s ease;
        }}

        .modal.active {{
            display: flex;
            align-items: center;
            justify-content: center;
        }}

        @keyframes fadeIn {{
            from {{ opacity: 0; }}
            to {{ opacity: 1; }}
        }}

        .modal-content {{
            background: white;
            border-radius: 16px;
            max-width: 95%;
            max-height: 95%;
            overflow: auto;
            animation: slideIn 0.3s ease;
            position: relative;
        }}

        @keyframes slideIn {{
            from {{
                transform: scale(0.9);
                opacity: 0;
            }}
            to {{
                transform: scale(1);
                opacity: 1;
            }}
        }}

        .modal-header {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            padding: 20px 30px;
            border-bottom: 1px solid #e2e8f0;
            position: sticky;
            top: 0;
            background: white;
            z-index: 10;
        }}

        .modal-header h2 {{
            color: #2d3748;
            font-size: 1.5rem;
        }}

        .close-btn {{
            background: none;
            border: none;
            font-size: 2rem;
            color: #718096;
            cursor: pointer;
            transition: color 0.2s;
            width: 40px;
            height: 40px;
            display: flex;
            align-items: center;
            justify-content: center;
            border-radius: 50%;
        }}

        .close-btn:hover {{
            color: #2d3748;
            background: #f7fafc;
        }}

        .modal-body {{
            padding: 30px;
        }}

        .modal-body img {{
            max-width: 100%;
            height: auto;
            border-radius: 8px;
            display: block;
            margin: 0 auto;
        }}

        .modal-description {{
            margin-top: 20px;
            padding: 15px;
            background: #f7fafc;
            border-radius: 8px;
            color: #4a5568;
            text-align: center;
        }}

        .footer {{
            text-align: center;
            padding: 20px;
            color: rgba(255, 255, 255, 0.8);
            font-size: 0.9rem;
        }}

        @media (max-width: 768px) {{
            .charts-grid {{
                grid-template-columns: 1fr;
            }}

            .header h1 {{
                font-size: 1.8rem;
            }}

            .charts-section {{
                padding: 20px;
            }}
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>{company_name}</h1>
            <div class="subtitle">股票代码: {company_code}</div>
            <div class="datetime">生成时间: {datetime.now().strftime('%Y年%m月%d日 %H:%M:%S')}</div>
        </div>

        <div class="charts-section">
            <h2 class="section-title">📊 财务分析图表总览 (共{len(chart_files)}张)</h2>
            <p style="color: #718096; margin-bottom: 20px; font-size: 0.9rem;">
                💡 点击任意图表查看大图详情
            </p>
            <div class="charts-grid">
                {self._get_charts_html(chart_files)}
            </div>
        </div>

        <div class="footer">
            <p>金融数据分析系统 | 数据仅供参考，投资有风险</p>
        </div>
    </div>

    {self._get_modals_html(chart_files)}

    <script>
        function openModal(filename) {{
            const modal = document.getElementById('modal-' + filename);
            if (modal) {{
                modal.classList.add('active');
                document.body.style.overflow = 'hidden';
            }}
        }}

        function closeModal(filename) {{
            const modal = document.getElementById('modal-' + filename);
            if (modal) {{
                modal.classList.remove('active');
                document.body.style.overflow = 'auto';
            }}
        }}

        window.onclick = function(event) {{
            if (event.target.classList.contains('modal')) {{
                event.target.classList.remove('active');
                document.body.style.overflow = 'auto';
            }}
        }}

        document.addEventListener('keydown', function(event) {{
            if (event.key === 'Escape') {{
                const activeModal = document.querySelector('.modal.active');
                if (activeModal) {{
                    activeModal.classList.remove('active');
                    document.body.style.overflow = 'auto';
                }}
            }}
        }});
    </script>
</body>
</html>"""

        output_path = os.path.join(self.output_dir, 'dashboard.html')
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(html_content)

        print(f"Dashboard saved: {output_path}")
        return output_path

    def _get_charts_html(self, chart_files: List[str]) -> str:
        cards_html = []

        sorted_files = []
        for ordered_file in self.CHART_ORDER:
            if ordered_file in chart_files:
                sorted_files.append(ordered_file)

        for f in chart_files:
            if f not in sorted_files and f in self.CHART_INFO:
                sorted_files.append(f)

        for filename in sorted_files:
            info = self.CHART_INFO.get(filename, {
                'title': filename.replace('.png', ''),
                'description': '',
                'category': 'other'
            })

            image_path = os.path.join(self.output_dir, filename)
            if not os.path.exists(image_path):
                continue

            img_base64 = self._image_to_base64(image_path)
            if not img_base64:
                continue

            card_html = f"""
            <div class="chart-card" onclick="openModal('{filename}')">
                <div class="chart-preview">
                    <img src="data:image/png;base64,{img_base64}" alt="{info['title']}">
                </div>
                <div class="chart-info">
                    <h3>{info['title']}</h3>
                    <p>{info['description']}</p>
                    <span class="category-tag category-{info['category']}">{self._get_category_name(info['category'])}</span>
                </div>
            </div>
            """
            cards_html.append(card_html)

        return '\n'.join(cards_html) if cards_html else '<p style="text-align: center; color: #718096;">暂无图表</p>'

    def _get_modals_html(self, chart_files: List[str]) -> str:
        modals_html = []

        for filename in chart_files:
            if filename not in self.CHART_INFO:
                continue

            info = self.CHART_INFO[filename]
            image_path = os.path.join(self.output_dir, filename)

            if not os.path.exists(image_path):
                continue

            img_base64 = self._image_to_base64(image_path)
            if not img_base64:
                continue

            modal_html = f"""
            <div id="modal-{filename}" class="modal">
                <div class="modal-content">
                    <div class="modal-header">
                        <h2>{info['title']}</h2>
                        <button class="close-btn" onclick="closeModal('{filename}')">&times;</button>
                    </div>
                    <div class="modal-body">
                        <img src="data:image/png;base64,{img_base64}" alt="{info['title']}">
                        {f'<p class="modal-description">{info["description"]}</p>' if info.get('description') else ''}
                    </div>
                </div>
            </div>
            """
            modals_html.append(modal_html)

        return '\n'.join(modals_html)
