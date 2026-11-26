# A股短线龙头战法实盘系统（第一版）

## 当前版本包含
- 手机优先暗黑网页
- AKShare公开行情接入（优先东方财富公开行情）
- 沪深主板普通股票池筛选：排除科创板、创业板、北交所、ST/退市标记
- 市场上涨/下跌家数、涨停/跌停数量
- 当日涨停池、跌停池、行业/概念板块数据展示
- 数据源异常时显示错误，不使用模拟行情
- 45秒服务端缓存（可配置）

## 重要限制
本版是可运行的第一阶段，不应被误认为完整的自动龙头识别系统。
- AKShare数据来自公开网站接口，不是交易所专线行情；实时性、可用性受源站和网络影响。
- 东方财富行情接口可能限流。发生限流时接口会报错，页面显示暂无数据。
- 当日涨停池字段不等于经过历史核验的连板高度。当前界面不会自行编造连板高度。
- 题材页显示数据源板块字段；龙头/中军/补涨/新周期评分引擎尚未完成。
- 不含自动交易、自动买卖点或盈利保证。

## 本地运行
建议 Python 3.11。
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app --host 0.0.0.0 --port 8000
```
浏览器访问 http://127.0.0.1:8000

## 公网部署
### 方案A：Render运行Python后端
1. 将项目上传到你自己的GitHub仓库。
2. 在Render选择 New -> Blueprint，连接仓库并读取 render.yaml。
3. 部署后获得后端地址，例如 https://你的服务.onrender.com。
4. 当前页面与API由同一FastAPI服务提供，因此部署完成后直接访问该地址即可。
5. Render免费实例可能休眠、冷启动，免费政策可能调整；不能保证后台持续扫描。

### 方案B：Cloudflare
Cloudflare Workers/Static Assets适合托管前端和边缘API，但不能直接运行本项目所需的Python/AKShare运行环境。
可将Python后端部署到支持Python的主机，再用Cloudflare域名/代理接入。不要把Python行情采集代码直接塞进Workers。

## 下一阶段建议
1. 增加历史涨停池逐日抓取，计算真实连板高度、晋级率、断板表现。
2. 增加板块成分股映射，计算题材扩散速度、龙头/中军/补涨关系。
3. 增加炸板率和竞价数据（仅在有可核验数据源时）。
4. 增加用户自定义排除名单和100亿元市值上限。
5. 增加SQLite/D1持久化推荐与复盘记录。
6. 加入逐战法独立评分与历史样本验证。

## 数据来源
- AKShare项目及其接口文档：https://github.com/akfamily/akshare
- 东方财富公开行情数据由AKShare相关接口封装获取。
