from sqlalchemy import Column, String, Integer, BigInteger, Float, Date, DateTime, Boolean, Text, JSON, UniqueConstraint, ForeignKey, Index
from datetime import datetime
from .database import Base


class StockMaster(Base):
    __tablename__ = "stocks_master"

    stock_id = Column(String, primary_key=True)
    stock_name = Column(String, nullable=False)
    market = Column(String, default="twse")      # twse | tpex | emerging (新增)
    industry_name = Column(String, nullable=False)
    chain = Column(String, nullable=True)        # supply chain tier (upstream/midstream/downstream), Fugle only
    sub_industry = Column(String, nullable=True) # sub-industry category, Fugle only
    is_active = Column(Boolean, default=True)
    source = Column(String, default="fugle")     # fugle | finmind (新增)
    source_version = Column(String, nullable=True)  # 版本號或更新時間戳記 (新增)


class DailyPrice(Base):
    __tablename__ = "daily_price"

    id = Column(Integer, primary_key=True, autoincrement=True)
    trade_date = Column(Date, nullable=False)
    stock_id = Column(String, nullable=False)
    open_price = Column(Float)
    high_price = Column(Float)
    low_price = Column(Float)
    close_price = Column(Float)
    volume = Column(Float)
    turnover = Column(Float)
    avg_price = Column(Float)
    spread = Column(Float, nullable=True)         # 漲跌幅 (新增)
    source = Column(String, default="twse")       # twse | finmind (新增)
    ingested_at = Column(DateTime, default=datetime.utcnow)  # 資料進入時間戳記 (新增)

    __table_args__ = (UniqueConstraint("trade_date", "stock_id", name="uq_price_date_stock"),)


class InstStockFlow(Base):
    __tablename__ = "inst_stock_flow"

    id = Column(Integer, primary_key=True, autoincrement=True)
    trade_date = Column(Date, nullable=False)
    stock_id = Column(String, nullable=False)
    inst_type = Column(String, nullable=False)  # foreign | trust | dealer
    buy_shares = Column(Float, default=0)
    sell_shares = Column(Float, default=0)
    net_shares = Column(Float, default=0)
    buy_amount_est = Column(Float, default=0)
    sell_amount_est = Column(Float, default=0)
    net_amount_est = Column(Float, default=0)
    source = Column(String, default="twse")       # twse | finmind (新增)
    ingested_at = Column(DateTime, default=datetime.utcnow)  # 資料進入時間戳記 (新增)

    __table_args__ = (
        UniqueConstraint("trade_date", "stock_id", "inst_type", name="uq_flow_date_stock_inst"),
    )


class IndustryDailyFlow(Base):
    __tablename__ = "industry_daily_flow"

    id = Column(Integer, primary_key=True, autoincrement=True)
    trade_date = Column(Date, nullable=False)
    industry_name = Column(String, nullable=False)
    total_buy_amount = Column(Float, default=0)
    total_sell_amount = Column(Float, default=0)
    total_net_amount = Column(Float, default=0)
    foreign_net_amount = Column(Float, default=0)
    trust_net_amount = Column(Float, default=0)
    dealer_net_amount = Column(Float, default=0)
    streak = Column(Integer, default=0, nullable=False)

    __table_args__ = (
        UniqueConstraint("trade_date", "industry_name", name="uq_industry_date"),
    )


class BrokerTrade(Base):
    __tablename__ = "broker_trade"

    id = Column(Integer, primary_key=True, autoincrement=True)
    trade_date = Column(Date, nullable=False)
    stock_id = Column(String, nullable=False)
    broker_id = Column(String, nullable=False)   # TWSE BSR 4-digit code
    broker_name = Column(String, nullable=False)  # e.g. "元大", "凱基台北"
    buy_shares = Column(Float, default=0)
    sell_shares = Column(Float, default=0)
    net_shares = Column(Float, default=0)
    source = Column(String, default="twse")       # twse | finmind (新增)
    ingested_at = Column(DateTime, default=datetime.utcnow)  # 資料進入時間戳記 (新增)

    __table_args__ = (
        UniqueConstraint("trade_date", "stock_id", "broker_id", name="uq_broker_date_stock"),
    )


# ============================================================================
# 新增表格 — Phase 1 FinMind 遷移
# ============================================================================

class DailyValuation(Base):
    """
    日常估值表：P/E 比、P/B 比、股息殖利率等
    數據來源：FinMind TaiwanStockPER
    更新頻率：每日
    """
    __tablename__ = "daily_valuation"

    id = Column(Integer, primary_key=True, autoincrement=True)
    trade_date = Column(Date, nullable=False)
    stock_id = Column(String, nullable=False)
    per = Column(Float, nullable=True)            # 本益比
    pbr = Column(Float, nullable=True)            # 股價淨值比
    dividend_yield = Column(Float, nullable=True) # 股息殖利率
    source = Column(String, default="finmind")
    ingested_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint("trade_date", "stock_id", name="uq_valuation_date_stock"),
    )


class MonthlyRevenue(Base):
    """
    月營收表：每月營收、年增率、月增率等
    數據來源：FinMind TaiwanStockMonthRevenue
    更新頻率：每月（通常月中公布上月資料）
    """
    __tablename__ = "monthly_revenue"

    id = Column(Integer, primary_key=True, autoincrement=True)
    revenue_month = Column(Date, nullable=False)  # 本月最後一天
    stock_id = Column(String, nullable=False)
    revenue = Column(Float, nullable=True)        # 月營收金額（百萬元）
    yoy_pct = Column(Float, nullable=True)        # 年增率 (%)
    mom_pct = Column(Float, nullable=True)        # 月增率 (%)
    source = Column(String, default="finmind")
    ingested_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint("revenue_month", "stock_id", name="uq_revenue_month_stock"),
    )


class FinancialStatement(Base):
    """
    財報項目表：營業收入、淨利、EPS、ROE 等
    數據來源：FinMind TaiwanStockFinancialStatements
    更新頻率：每季（通常隔月公布）
    """
    __tablename__ = "financial_statement"

    id = Column(Integer, primary_key=True, autoincrement=True)
    report_date = Column(Date, nullable=False)    # 財報公布日期或報告期間結束日
    stock_id = Column(String, nullable=False)
    item_name = Column(String, nullable=False)    # 營業收入、淨利、EPS、ROE 等
    item_code = Column(String, nullable=True)     # FinMind 原始代碼
    value = Column(Float, nullable=True)          # 數值
    period_type = Column(String, default="quarterly")  # quarterly | annual
    unit = Column(String, nullable=True)          # 單位（百萬、千元等）
    source = Column(String, default="finmind")
    ingested_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint("report_date", "stock_id", "item_name", name="uq_finstatement_date_stock_item"),
    )


class BrokerTradeRaw(Base):
    """
    券商交易原始數據（逐價分點）
    數據來源：FinMind TaiwanStockTradingDailyReport
    更新頻率：每日
    用途：支援未來的逐價分點分析
    """
    __tablename__ = "broker_trade_raw"

    id = Column(Integer, primary_key=True, autoincrement=True)
    trade_date = Column(Date, nullable=False)
    stock_id = Column(String, nullable=False)
    price = Column(Float, nullable=True)          # 成交價
    securities_trader_id = Column(String, nullable=False)  # 券商代碼
    securities_trader_name = Column(String, nullable=True)  # 券商名稱
    buy = Column(Float, default=0)                # 買進股數
    sell = Column(Float, default=0)               # 賣出股數
    source = Column(String, default="finmind")
    ingested_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        # 允許同一券商同一價格多筆交易
        # 使用索引加速查詢，但無單一主鍵
    )


class BrokerTradeAgg(Base):
    """
    券商交易聚合數據（每日彙總）
    數據來源：FinMind TaiwanStockTradingDailyReportSecIdAgg（推薦）
              或由 broker_trade_raw 聚合計算
    更新頻率：每日
    用途：支援現有 BrokerPanel 邏輯
    """
    __tablename__ = "broker_trade_agg"

    id = Column(Integer, primary_key=True, autoincrement=True)
    trade_date = Column(Date, nullable=False)
    stock_id = Column(String, nullable=False)
    broker_id = Column(String, nullable=False)   # 券商代碼（如 "0961"）
    broker_name = Column(String, nullable=True)   # 券商名稱
    buy_shares = Column(Float, default=0)
    sell_shares = Column(Float, default=0)
    net_shares = Column(Float, default=0)         # buy - sell
    source = Column(String, default="finmind")
    ingested_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint("trade_date", "stock_id", "broker_id", name="uq_broker_agg_date_stock_broker"),
    )


class User(Base):
    """
    使用者帳號（M18）
    認證方式：email + password（bcrypt hash）
    admin 帳號由啟動時 seeder 建立，可透過 ADMIN_EMAIL / ADMIN_PASSWORD 覆寫
    """
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    email = Column(String, nullable=False, unique=True, index=True)
    password_hash = Column(String, nullable=False)
    name = Column(String, nullable=True)
    is_admin = Column(Boolean, default=False, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    last_login_at = Column(DateTime, nullable=True)


class UserSession(Base):
    """
    Server-side session（M18）
    登入成功後建立一筆，session_id 以 httpOnly cookie 發給前端
    登出 / revoke 時把 revoked_at 設為 now()，不刪 row 保留稽核軌跡
    """
    __tablename__ = "user_sessions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String, nullable=False, unique=True, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    last_seen_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    user_agent = Column(String, nullable=True)
    ip_address = Column(String, nullable=True)
    revoked_at = Column(DateTime, nullable=True)


class UserWatchlist(Base):
    """
    使用者關注買進清單（M19）
    每個使用者一個清單，上限 30 檔（由 API 層強制）

    2026-05-03 起前端不再輸入 buy_date / avg_price；後端在 POST handler 自動填：
    - buy_date = 加入當天（台北 TZ）
    - avg_price = 該股最新 daily_price 的 (open + close) / 2
    這兩欄仍是 NOT NULL，作為 trade quality 分析的後端內部資料；不對外暴露。
    """
    __tablename__ = "user_watchlist"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    stock_id = Column(String, nullable=False)
    buy_date = Column(Date, nullable=False)
    # avg_price 沿用既有 daily_price.close_price 的 Float；M20 加碼建議納入運算前再一併換 Numeric(12, 4)
    avg_price = Column(Float, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("user_id", "stock_id", name="uq_watchlist_user_stock"),
    )


class MarginTrade(Base):
    """
    融資融券每日餘額（M23 訊號管線使用）
    資料來源：FinMind TaiwanStockMarginPurchaseShortSale
    更新頻率：每日
    M23 用途：判斷散戶融資追高 vs 法人吸貨對沖
    """
    __tablename__ = "margin_trade"

    trade_date = Column(Date, primary_key=True)
    stock_id = Column(String(16), primary_key=True)
    margin_balance = Column(BigInteger, nullable=True)   # 融資餘額（張，當日收盤）
    margin_change = Column(BigInteger, nullable=True)    # 當日融資餘額變化（today - yesterday）
    short_balance = Column(BigInteger, nullable=True)    # 融券餘額（張，當日收盤）
    short_change = Column(BigInteger, nullable=True)     # 當日融券餘額變化（today - yesterday）
    source = Column(String(16), default="finmind")
    ingested_at = Column(DateTime, default=datetime.utcnow)


class StockSharesOutstanding(Base):
    """
    發行股數每日快照（fishtail momentum upgrade 2026-07-15）
    資料來源：FinMind TaiwanStockShareholding 的 NumberOfSharesIssued
    更新頻率：每日
    用途：市值 = shares_issued × close_price；institution_buy_to_market_cap 分母
    """
    __tablename__ = "stock_shares_outstanding"

    trade_date = Column(Date, primary_key=True)
    stock_id = Column(String(16), primary_key=True)
    shares_issued = Column(BigInteger, nullable=True)      # 已發行普通股股數（股）
    foreign_shares_ratio = Column(Float, nullable=True)    # 外資持股比（%），順手保留供未來特徵
    source = Column(String(16), default="finmind")
    ingested_at = Column(DateTime, default=datetime.utcnow)


class SignalGenerationJob(Base):
    """
    M23 訊號管線 job 追蹤
    每次觸發（cron / 使用者 / admin）建一筆，前端 polling 進度條讀此表
    """
    __tablename__ = "signal_generation_jobs"

    job_id = Column(String(36), primary_key=True)              # uuid4
    snapshot_date = Column(Date, nullable=False, index=True)
    triggered_by = Column(String(64), nullable=False)          # "cron" | "user:{id}" | "admin:{id}"
    status = Column(String(16), nullable=False, index=True)    # pending | running | done | partial_failure | failed
    current_stage = Column(String(64), nullable=True)          # ingest | rank | candidate | filter | llm_research | llm_explain | persist
    progress_pct = Column(Integer, default=0, nullable=False)  # 0~100
    progress_label = Column(String(255), nullable=True)        # "正在分析第 12 / 45 檔"
    error_message = Column(Text, nullable=True)                # 失敗時填 traceback 摘要
    started_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    finished_at = Column(DateTime, nullable=True)


class SignalSnapshot(Base):
    """
    M23 每日訊號快照
    一天一筆（snapshot_date unique），重新產生則 UPSERT 覆蓋
    歷史保留所有日期，給未來評估 filter 與 LLM 註解品質
    """
    __tablename__ = "signal_snapshots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    snapshot_date = Column(Date, nullable=False, unique=True, index=True)
    market_context = Column(JSON, nullable=False)              # market_state / VIX / 加權 etc.
    watchlist = Column(JSON, nullable=False)                   # List[StockSignal]
    removed = Column(JSON, nullable=False)                     # List[RemovedItem]
    summary = Column(JSON, nullable=False)                     # leader_count / follower_count / etc.
    candidate_pool_size = Column(Integer, nullable=True)       # filter 前候選數
    final_watchlist_size = Column(Integer, nullable=True)      # filter 後 WATCH 數
    llm_model = Column(String(64), nullable=True)              # e.g. gpt-4o-search-preview
    llm_total_tokens = Column(Integer, nullable=True)          # cost tracking
    prompt_version = Column(                                   # 產生這份快照的 prompt 版本（v1 / v2 …）
        String(16), nullable=False, default="v1", server_default="v1"
    )
    generated_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    job_id = Column(
        String(36),
        ForeignKey("signal_generation_jobs.job_id", ondelete="SET NULL"),
        nullable=True,
    )


class JevEvaluationCache(Base):
    """Reusable, point-in-time cache for Jev Shadow Mode evaluations.

    The cache key includes the source content/thesis/history/question/model
    versions, so a repeated URL alone can never incorrectly reuse a result.
    This table is additive and is intentionally separate from the production
    P3/P4 snapshot tables.
    """

    __tablename__ = "jev_evaluation_cache"

    id = Column(Integer, primary_key=True, autoincrement=True)
    cache_key = Column(String(64), nullable=False, unique=True, index=True)
    stock_id = Column(String(32), nullable=False, index=True)
    news_id = Column(String(64), nullable=True, index=True)
    source_url = Column(Text, nullable=True)
    source_published_at = Column(String(32), nullable=True, index=True)
    input_hash = Column(String(64), nullable=False)
    historical_evidence_version = Column(String(64), nullable=False)
    question_version = Column(String(64), nullable=False)
    model = Column(String(64), nullable=False)
    status = Column(String(32), nullable=False)
    evidence = Column(JSON, nullable=True)
    raw_model_output = Column(JSON, nullable=True)
    usage = Column(JSON, nullable=True)
    latency_ms = Column(Integer, nullable=True)
    error_message = Column(Text, nullable=True)
    evaluated_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class SignalWatchHit(Base):
    """
    M23 訊號追蹤命中表
    一列代表某個 snapshot_date 命中的一檔 watchlist 股票。
    同日重產時以 (snapshot_date, stock_id) 覆蓋。
    """
    __tablename__ = "signal_watch_hits"

    id = Column(Integer, primary_key=True, autoincrement=True)
    snapshot_date = Column(Date, nullable=False, index=True)
    stock_id = Column(String, nullable=False, index=True)
    stock_name = Column(String, nullable=False)
    signal_type = Column(String(16), nullable=False)          # LEADER | FOLLOWER | LAGGARD
    industry_name = Column(String, nullable=True)
    sub_industry = Column(String, nullable=True)
    business_summary = Column(Text, nullable=True)
    reason = Column(Text, nullable=False)
    # 2026-08-11：正式推薦頁併入魚尾單一入口，補這三欄讓魚尾詳情 popup 能顯示完整內容
    # （舊 row 沒有這幾欄，nullable；`reason` 本身已含【題材】【資金】【籌碼】【融券】
    # 分段文字，這三欄是額外補充，不是取代）
    recommendation_thesis = Column(Text, nullable=True)
    relative_advantage = Column(Text, nullable=True)
    margin_analysis = Column(JSON, nullable=True)
    # M27 Market Regime v2 Production Integration（2026-09-04）：Global Selector
    # 對這檔候選的「市場逆風韌性」質化判斷（STRONG/ADEQUATE/WEAK）+ 一句話理由；
    # market_environment 沒送進 LLM 輸入時（shadow/off 模式或舊快照）為 NULL。
    market_resilience = Column(String(16), nullable=True)
    market_context_reason = Column(Text, nullable=True)
    theme = Column(JSON, nullable=False)
    group_info = Column(JSON, nullable=False)
    leader_check = Column(JSON, nullable=False)
    signals = Column(JSON, nullable=False)
    # v2.1 fishtail momentum upgrade（2026-07-15）：spec §9.2 第一批動能特徵
    # （return_5d/20d/60d、RS percentiles、rs_rank_improvement_5d、momentum_score、
    #   market_regime_detail…）；audit / 回測歸因用，nullable（舊 row 無資料）
    signal_metrics = Column(JSON, nullable=True)
    prompt_version = Column(                                   # 命中當天所用 prompt 版本（v1 / v2 …）
        String(16), nullable=False, default="v1", server_default="v1"
    )
    baseline_trade_date = Column(Date, nullable=True)
    baseline_price = Column(Float, nullable=True)
    latest_eval_trade_date = Column(Date, nullable=True)
    latest_eval_price = Column(Float, nullable=True)
    return_pct = Column(Float, nullable=True)
    max_positive_return_pct = Column(Float, nullable=True)
    max_positive_return_trade_date = Column(Date, nullable=True)
    max_negative_return_pct = Column(Float, nullable=True)
    max_negative_return_trade_date = Column(Date, nullable=True)
    snapshot_generated_at = Column(DateTime, nullable=True)
    job_id = Column(
        String(36),
        ForeignKey("signal_generation_jobs.job_id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("snapshot_date", "stock_id", name="uq_signal_watch_hit_date_stock"),
    )


class SignalObservation(Base):
    """P4 lifecycle episode for a stock formally recommended by P3.

    This table is intentionally independent from ``signal_watch_hits``.  Hits retain
    their historical performance/archive meaning; stopping an observation never
    deletes a hit and never represents a SELL action.
    """

    __tablename__ = "signal_observations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    stock_id = Column(String, nullable=False, index=True)
    stock_name = Column(String, nullable=False)
    asset_type = Column(String(24), nullable=False, default="COMMON_STOCK")
    episode_id = Column(String(36), nullable=False, unique=True, index=True)
    status = Column(String(16), nullable=False, default="OBSERVING", index=True)
    started_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    started_signal_date = Column(Date, nullable=False, index=True)
    stopped_at = Column(DateTime, nullable=True)
    stop_reason_code = Column(String(64), nullable=True)
    stop_reason = Column(Text, nullable=True)
    last_review_date = Column(Date, nullable=True, index=True)
    latest_decision = Column(String(32), nullable=True)
    consecutive_caution_count = Column(Integer, nullable=False, default=0)
    # Consecutive STOP_OBSERVING confirmations while status==STOPPED (day of
    # first stop counts as 1). Resets to 0 on any CONTINUE/CAUTION decision.
    # Reaching STOP_CONFIRM_THRESHOLD finalizes a SignalObservationArchive
    # row; the observation row itself is never deleted or altered further.
    # 2026-08-12: STOP_CONFIRM_THRESHOLD defaults to 1, so in practice the
    # first STOP already finalizes -- see the constant's docstring in
    # observation_lifecycle.py for why the multi-day confirmation buffer
    # was traded away for immediate removal.
    stop_confirm_count = Column(Integer, nullable=False, default=0)
    baseline_quality = Column(String(32), nullable=False, default="P3_COMPLETE")
    initial_snapshot_json = Column(JSON, nullable=False)
    latest_snapshot_json = Column(JSON, nullable=True)
    selection_version = Column(String(32), nullable=True)
    # 2026-08-18：P4 Observation Lifecycle v2（假突破防誤殺）——COMPOSITE_RISK_EXCLUDE
    # 不再立即 STOP，改進入「待確認」狀態，這幾欄記錄該狀態機的進度。
    # `pending_stop_status` 只會是 "ACTIVE" 或 NULL（清空＝沒有進行中的待確認風險）。
    # `pending_stop_since`／`pending_stop_trigger_snapshot` 固定停在第一次觸發那天，
    # 不隨後續複核更新，讓 recovery 判斷永遠跟「原始觸發那天」的 K 棒/籌碼比較。
    pending_stop_status = Column(String(16), nullable=True)
    pending_stop_reason = Column(String(64), nullable=True)
    pending_stop_since = Column(Date, nullable=True)
    pending_stop_trigger_snapshot = Column(JSON, nullable=True)
    pending_stop_review_count = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "stock_id",
            "started_signal_date",
            name="uq_signal_observation_stock_start",
        ),
    )


class SignalObservationArchive(Base):
    """P4 lifecycle final archive.

    An observation lands here only after P4 confirms STOP_OBSERVING on
    ``STOP_CONFIRM_THRESHOLD`` consecutive review days with no CONTINUE/
    CAUTION recovery in between (default 1, i.e. the first STOP already
    finalizes -- see the constant's docstring in observation_lifecycle.py).
    Purely additive: the source ``signal_observations`` row is never
    deleted, so existing P6 outcome joins against it are unaffected.

    ``exit_price``/``return_pct`` are filled in a day late by design: the
    archive row is written the moment the confirmation threshold lands, but
    the "next trading day's (open+close)/2" exit price does not exist yet
    at that moment. A settlement pass backfills it once that day's
    ``daily_price`` row is available (see
    ``_settle_pending_archive_exits`` in observation_lifecycle.py).
    """

    __tablename__ = "signal_observation_archives"

    id = Column(Integer, primary_key=True, autoincrement=True)
    observation_id = Column(
        Integer,
        ForeignKey("signal_observations.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    episode_id = Column(String(36), nullable=False, index=True)
    stock_id = Column(String, nullable=False, index=True)
    stock_name = Column(String, nullable=False)
    started_signal_date = Column(Date, nullable=False)
    first_stop_date = Column(Date, nullable=False)
    archived_date = Column(Date, nullable=False, index=True)
    stop_reason_code = Column(String(64), nullable=True)
    stop_reason = Column(Text, nullable=True)
    entry_price = Column(Float, nullable=True)
    exit_trade_date = Column(Date, nullable=True)
    exit_price = Column(Float, nullable=True)
    return_pct = Column(Float, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class SignalObservationReview(Base):
    """One idempotent P4 lifecycle review per observation and trading date."""

    __tablename__ = "signal_observation_reviews"

    id = Column(Integer, primary_key=True, autoincrement=True)
    observation_id = Column(
        Integer,
        ForeignKey("signal_observations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    review_date = Column(Date, nullable=False, index=True)
    decision = Column(String(32), nullable=False)
    reason_codes = Column(JSON, nullable=False)
    reason = Column(Text, nullable=False)
    caution_dimensions = Column(JSON, nullable=False)
    failed_dimensions = Column(JSON, nullable=False)
    backend_evidence_json = Column(JSON, nullable=True)
    external_assessment_json = Column(JSON, nullable=True)
    market_context_json = Column(JSON, nullable=True)
    persistence_warning_json = Column(JSON, nullable=True)
    technical_status = Column(String(32), nullable=True)
    # 2026-08-13：P4 每日複核時本來就會重算一次 momentum_score（build_current_
    # tracking_evidence 內呼叫 momentum.compute_momentum_score，用跟 P3 完全相同的
    # momentum_frame／公式），過去只拿來衍生 momentum_phase 等欄位，算完即丟。這裡
    # 補存下來，讓「動能分數歷史折線圖」在 P3 沒有再次選中該股的那幾天也有資料點
    # （P3 選中的那幾天仍以 signal_watch_hits.signal_metrics.momentum_score 為主，
    # 兩者數值上是同一套公式，只是 P3 的分數額外附帶「當天贏過其他候選」的訊號）。
    momentum_score = Column(Float, nullable=True)
    prompt_version = Column(String(32), nullable=False)
    state_machine_version = Column(String(32), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "observation_id",
            "review_date",
            name="uq_signal_observation_review_date",
        ),
    )


class SignalOutcomeMetric(Base):
    """P6 read-only Day10 materialized outcome for one P3 global-eligible item."""

    __tablename__ = "signal_outcome_metrics"

    id = Column(Integer, primary_key=True, autoincrement=True)
    signal_date = Column(Date, nullable=False, index=True)
    stock_id = Column(String, nullable=False, index=True)
    stock_name = Column(String, nullable=False)
    asset_type = Column(String(24), nullable=False, default="COMMON_STOCK")
    p3_decision = Column(String(24), nullable=False, index=True)
    global_eligible = Column(Boolean, nullable=False, default=True)
    recommendation_rank = Column(Integer, nullable=True, index=True)
    backend_priority_rank = Column(Integer, nullable=True, index=True)
    rank_override = Column(Boolean, nullable=False, default=False)
    rank_override_reason = Column(Text, nullable=True)
    selection_reason_code = Column(String(64), nullable=True, index=True)
    selection_reason = Column(Text, nullable=True)
    theme_cluster = Column(String(128), nullable=True, index=True)
    observation_status = Column(String(16), nullable=True, index=True)
    stop_date = Column(Date, nullable=True)
    stop_reason = Column(Text, nullable=True)
    entry_trade_date = Column(Date, nullable=True)
    entry_price = Column(Float, nullable=True)
    exit_trade_date = Column(Date, nullable=True)
    exit_price = Column(Float, nullable=True)
    outcome_return_pct = Column(Float, nullable=True)
    outcome_label = Column(String(32), nullable=False, index=True)
    matured_at = Column(Date, nullable=True, index=True)
    outcome_horizon = Column(String(16), nullable=False, default="DAY10")
    outcome_definition_version = Column(
        String(32), nullable=False, default="day10_v1", index=True
    )
    entry_price_definition = Column(
        String(64), nullable=False, default="signal_date_close"
    )
    exit_price_definition = Column(
        String(64), nullable=False, default="tenth_subsequent_market_trade_date_close"
    )
    selection_version = Column(String(64), nullable=True, index=True)
    prompt_family_version = Column(String(32), nullable=True, index=True)
    research_prompt_version = Column(String(64), nullable=True, index=True)
    assessment_prompt_version = Column(String(64), nullable=True, index=True)
    global_selector_version = Column(String(64), nullable=True, index=True)
    reason_prompt_version = Column(String(64), nullable=True, index=True)
    tracking_prompt_version = Column(String(64), nullable=True, index=True)
    tracking_state_machine_version = Column(String(64), nullable=True, index=True)
    momentum_score_version = Column(String(64), nullable=True, index=True)
    # M27 Market Regime v2（2026-09-04）：讓 P6 可以依市場環境分組看 outcome
    # 品質（見 app/signals/market_stress.py）。純新增分析維度，`analytics
    # 不回饋 production`（不會反過來影響 regime/stress 的判斷門檻）。舊 row
    # 全部是 NULL（regime v2 上線前的快照沒有這個資訊，不回溯造假）。
    trend_regime = Column(String(24), nullable=True, index=True)
    market_stress = Column(String(16), nullable=True, index=True)
    effective_market_state = Column(String(24), nullable=True, index=True)
    metadata_json = Column(JSON, nullable=False, default=dict)
    calculated_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "signal_date",
            "stock_id",
            "outcome_horizon",
            "outcome_definition_version",
            name="uq_signal_outcome_metric",
        ),
        Index(
            "ix_signal_outcome_decision_label_date",
            "p3_decision",
            "outcome_label",
            "signal_date",
        ),
    )


class SignalObservationOutcomeMetric(Base):
    """P6 post-stop and lifecycle analytics cache; never read by P4."""

    __tablename__ = "signal_observation_outcome_metrics"

    id = Column(Integer, primary_key=True, autoincrement=True)
    observation_id = Column(
        Integer,
        ForeignKey("signal_observations.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    episode_id = Column(String(36), nullable=False, index=True)
    stock_id = Column(String, nullable=False, index=True)
    started_signal_date = Column(Date, nullable=False)
    stop_date = Column(Date, nullable=True, index=True)
    stop_reason_code = Column(String(64), nullable=True)
    stop_category = Column(String(32), nullable=True)
    trading_days_to_stop = Column(Integer, nullable=True)
    post_stop_day10_return_pct = Column(Float, nullable=True)
    premature_stop_candidate = Column(Boolean, nullable=False, default=False)
    hit_minus10_date = Column(Date, nullable=True)
    stopped_before_minus10 = Column(Boolean, nullable=True)
    trading_days_before_minus10 = Column(Integer, nullable=True)
    next_episode_id = Column(String(36), nullable=True)
    trading_days_to_rerecommend = Column(Integer, nullable=True)
    definition_version = Column(
        String(64),
        nullable=False,
        default="p6_observation_outcome_v1",
        index=True,
    )
    premature_stop_definition_version = Column(
        String(64),
        nullable=False,
        default="stop_day10_plus10_v1",
    )
    calculated_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class SignalOutcomeReviewQueue(Base):
    """Human-only P6 review notes; deliberately detached from production decisions."""

    __tablename__ = "signal_outcome_review_queue"

    id = Column(Integer, primary_key=True, autoincrement=True)
    source_type = Column(String(32), nullable=False)
    source_key = Column(String(160), nullable=False)
    category = Column(String(64), nullable=False, index=True)
    stock_id = Column(String, nullable=False, index=True)
    signal_date = Column(Date, nullable=True, index=True)
    observation_id = Column(Integer, nullable=True, index=True)
    review_status = Column(String(16), nullable=False, default="UNREVIEWED", index=True)
    review_note = Column(Text, nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    reviewed_by = Column(String(128), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("source_type", "source_key", "category", name="uq_outcome_review_source"),
    )


class SignalWatchCompletedArchive(Base):
    """
    M23 訊號追蹤期滿後封存表（retention = 30 個交易日）。

    一列代表一檔股票完成一個追蹤 cycle 的摘要；若同檔股票未來重新進入新的追蹤期，
    會以新的 first_seen_date 再新增一列。

    歷史備註：2026-04 上線時 retention = 40，2026-05-21 全面調整為 30
    （含 column 名稱與 closure_reason enum 字面值）；舊 `return_day_40_pct` column
    與 `completed_40_days` 字面值由 lifespan migration 一次性 DROP + UPDATE。
    """
    __tablename__ = "signal_watch_completed_archives"

    id = Column(Integer, primary_key=True, autoincrement=True)
    stock_id = Column(String, nullable=False, index=True)
    stock_name = Column(String, nullable=False)
    industry_name = Column(String, nullable=True)
    sub_industry = Column(String, nullable=True)
    first_seen_date = Column(Date, nullable=False, index=True)
    latest_hit_date = Column(Date, nullable=False)
    hit_count = Column(Integer, nullable=False, default=1)
    latest_signal_type = Column(String(16), nullable=False)
    baseline_trade_date = Column(Date, nullable=True)
    baseline_price = Column(Float, nullable=True)
    return_day_10_pct = Column(Float, nullable=True)
    return_day_20_pct = Column(Float, nullable=True)
    return_day_30_pct = Column(Float, nullable=True)
    max_positive_return_pct = Column(Float, nullable=True)
    max_positive_return_trade_date = Column(Date, nullable=True)
    max_negative_return_pct = Column(Float, nullable=True)
    max_negative_return_trade_date = Column(Date, nullable=True)
    completed_trade_date = Column(Date, nullable=False, index=True)
    closure_reason = Column(
        String(32),
        nullable=False,
        default="completed_30_days",
        server_default="completed_30_days",
    )
    prompt_version = Column(                                   # 此 cycle 涵蓋的 prompt 版本集合（逗號相連，如 "v6,v7_research"）
        String(64), nullable=False, default="v1", server_default="v1"
    )
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("stock_id", "first_seen_date", name="uq_signal_watch_completed_cycle"),
    )


class SignalWatchStoppedObservation(Base):
    """
    2026-08-13：獨立的「停止觀察的股票」表——與 `SignalWatchCompletedArchive`（追蹤期滿
    封存表）欄位格式完全一致，但這是一張全新的表，從建立當下才開始有資料（不回填任何
    歷史結算紀錄）。

    背景：既有 `signal_watch_completed_archives` 累積了策略大改版前後混雜的紀錄
    （多次 prompt / regime gate / candidate pool 規則調整），拿來評估「目前這套策略的
    停止觀察表現」會混進舊策略的雜訊。這張表刻意留一個乾淨的起點，任何原因（30 日期滿／
    停損提前結算／回落停利提前結算／P4 判定停止觀察／未來若有其他人工重置）造成一檔股票
    被移出追蹤，都會同時寫進這張表——`_upsert_completed_archive` 呼叫的地方都會同步呼叫
    `_upsert_stopped_observation`，兩張表的資料來源與寫入時機完全相同，只差在這張表沒有
    任何歷史資料。

    不要對這張表做歷史回填；若未來又要重新「歸零」，直接清空這張表重新開始即可（欄位
    unique constraint 保證重跑不會產生重複列）。
    """
    __tablename__ = "signal_watch_stopped_observations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    stock_id = Column(String, nullable=False, index=True)
    stock_name = Column(String, nullable=False)
    industry_name = Column(String, nullable=True)
    sub_industry = Column(String, nullable=True)
    first_seen_date = Column(Date, nullable=False, index=True)
    latest_hit_date = Column(Date, nullable=False)
    hit_count = Column(Integer, nullable=False, default=1)
    latest_signal_type = Column(String(16), nullable=False)
    baseline_trade_date = Column(Date, nullable=True)
    baseline_price = Column(Float, nullable=True)
    return_day_10_pct = Column(Float, nullable=True)
    return_day_20_pct = Column(Float, nullable=True)
    return_day_30_pct = Column(Float, nullable=True)
    max_positive_return_pct = Column(Float, nullable=True)
    max_positive_return_trade_date = Column(Date, nullable=True)
    max_negative_return_pct = Column(Float, nullable=True)
    max_negative_return_trade_date = Column(Date, nullable=True)
    completed_trade_date = Column(Date, nullable=False, index=True)
    closure_reason = Column(
        String(32),
        nullable=False,
        default="completed_30_days",
        server_default="completed_30_days",
    )
    prompt_version = Column(
        String(64), nullable=False, default="v1", server_default="v1"
    )
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "stock_id", "first_seen_date", name="uq_signal_watch_stopped_observation_cycle"
        ),
    )


class WatchlistTradeQualitySnapshot(Base):
    """
    自選清單交易質量快照（M25）

    每日 ETL 完成後，cron 對全使用者 watchlist 跑 trade quality 並寫入此表，
    L0 首頁自選清單表格直接讀此表（不重打 OpenAI）；
    使用者手動跑 trade quality（入口 A）也會寫入此表，自動累積歷史快照。

    Unique by (user_id, stock_id, buy_date, snapshot_trade_date)：
    同一個使用者對同檔同買進日，每個交易日只存一份快照；同日重跑覆蓋。

    source 欄位：
    - cron: 每日 GitHub Actions 自動跑
    - manual: 使用者手動跑 /api/analysis/trade-quality
    - on_demand: 自選清單表格載入時對沒今日快照的個股觸發 refresh

    status='failed' 的 row 仍佔用 unique key（避免重複 retry 寫多筆），
    前端讀到 failed → fallback 顯示上一筆 ok 快照 + 重試按鈕。
    """
    __tablename__ = "watchlist_trade_quality_snapshots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    stock_id = Column(String(20), nullable=False, index=True)
    buy_date = Column(Date, nullable=False)
    snapshot_trade_date = Column(Date, nullable=False, index=True)

    # M17 trade quality payload（與 TradeQualityResponse 對齊）
    rating = Column(String(20), nullable=True)              # STRONG_BUY/BUY/NEUTRAL/WATCH/RUN
    rating_label = Column(String(40), nullable=True)
    classification = Column(String(2), nullable=True)       # A/B/C
    market_state = Column(String(20), nullable=True)
    quadrant = Column(String(8), nullable=True)
    expectation_gap = Column(String(20), nullable=True)
    action = Column(String(40), nullable=True)
    summary = Column(Text, nullable=True)
    core_logic = Column(Text, nullable=True)
    risk_level = Column(String(20), nullable=True)
    target_price_low = Column(Float, nullable=True)
    target_price_high = Column(Float, nullable=True)
    time_horizon_days = Column(Integer, nullable=True)
    exit_price_low = Column(Float, nullable=True)
    exit_price_high = Column(Float, nullable=True)
    max_holding_days = Column(Integer, nullable=True)
    report_markdown = Column(Text, nullable=True)
    key_factors = Column(JSON, nullable=True)               # [{category, level, trend, note}, ...]
    sections_json = Column(JSON, nullable=True)             # M3: {action_one_liner, industry_section, ...}

    # Cache / 觸發 metadata
    source = Column(String(16), nullable=False)             # manual / on_demand / cron
    status = Column(String(16), nullable=False, default="ok")  # ok / failed
    error_message = Column(Text, nullable=True)
    generated_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "user_id", "stock_id", "buy_date", "snapshot_trade_date",
            name="uq_wtqs_user_stock_buy_snapshot",
        ),
    )


class TelegramChat(Base):
    """Telegram bot 註冊使用者（chat_id 唯一）。

    使用者透過 `list register <password>` 通過 SITE_GATE_PASSWORD 驗證後寫入此表；
    後續任何 list 指令會先檢查此表是否存在對應 chat_id，未註冊 → 拒絕。

    chat_id 原生為 Telegram int64；BigInteger 用以涵蓋 supergroup（負值）。
    與 users / user_watchlist 完全獨立，刻意不關聯，符合「Telegram 自成一套」設計。
    """
    __tablename__ = "telegram_chats"

    chat_id = Column(BigInteger, primary_key=True)
    password_verified_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    registered_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    last_seen_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    chat_label = Column(String, nullable=True)  # username / first_name，純顯示用


class TelegramWatchlistEntry(Base):
    """Telegram 觀察清單條目（與 user_watchlist 完全獨立，不共享資料）。

    每個 chat_id 上限 20 檔（service 層強制）；CASCADE 確保 chat 刪除時清空條目。
    """
    __tablename__ = "telegram_watchlist"

    id = Column(Integer, primary_key=True, autoincrement=True)
    chat_id = Column(
        BigInteger,
        ForeignKey("telegram_chats.chat_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    stock_id = Column(String, nullable=False)
    added_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("chat_id", "stock_id", name="uq_telegram_watchlist_chat_stock"),
    )


class TelegramTradeQualitySnapshot(Base):
    """Telegram chat 的 trade quality 快照（獨立於 M25 watchlist_trade_quality_snapshots）。

    寫入時機：
    - list run <代號>：背景任務跑完後寫一筆 source='manual'
    - list run all：跑完全清單後對每檔寫一筆 source='manual'
    - 每日 21:30 cron：對全 chat 全清單跑完寫 source='cron'

    list watch <代號> detail 讀 (chat_id, stock_id) 的最新一筆（依 snapshot_trade_date DESC）。
    沒有 buy_date 欄位 — Telegram 沒有「買進均價」概念，每次跑都用 DB 最新交易日當 buy_date。
    """
    __tablename__ = "telegram_trade_quality_snapshots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    chat_id = Column(
        BigInteger,
        ForeignKey("telegram_chats.chat_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    stock_id = Column(String, nullable=False, index=True)
    snapshot_trade_date = Column(Date, nullable=False, index=True)

    # M17 trade quality payload 精簡版（Telegram 顯示用 — 完整 report 用文字訊息推送）
    rating = Column(String(20), nullable=True)
    rating_label = Column(String(40), nullable=True)
    classification = Column(String(2), nullable=True)
    summary = Column(Text, nullable=True)
    target_price_low = Column(Float, nullable=True)
    target_price_high = Column(Float, nullable=True)
    exit_price_low = Column(Float, nullable=True)
    exit_price_high = Column(Float, nullable=True)
    report_markdown = Column(Text, nullable=True)
    key_factors = Column(JSON, nullable=True)

    source = Column(String(16), nullable=False)  # manual | cron
    status = Column(String(16), nullable=False, default="ok")  # ok | failed
    error_message = Column(Text, nullable=True)
    generated_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "chat_id", "stock_id", "snapshot_trade_date",
            name="uq_telegram_tqs_chat_stock_date",
        ),
    )


class IndustryMapping(Base):
    """
    產業分類對照表（雙軌驗證用）
    用途：在 Fugle 和 FinMind 之間進行產業分類對照
    特點：記錄雙方的產業分類，並標記是否一致
    """
    __tablename__ = "industry_mapping"

    id = Column(Integer, primary_key=True, autoincrement=True)
    stock_id = Column(String, nullable=False, unique=True)
    industry_fugle = Column(String, nullable=True)        # Fugle 大產業
    sub_industry_fugle = Column(String, nullable=True)    # Fugle 子產業
    industry_finmind = Column(String, nullable=True)      # FinMind 大產業
    sub_industry_finmind = Column(String, nullable=True)  # FinMind 子產業
    consensus = Column(Boolean, default=False)           # 兩邊是否一致
    last_check_date = Column(Date)
    source = Column(String, default="manual_review")
    notes = Column(String, nullable=True)                 # 備註


class SecurityClassification(Base):
    """
    Phase 1 Canonical Market Classification（2026-07-21）。

    涵蓋所有 `stocks_master` 證券（普通股/金融股/特別股/TDR/REIT/指數佔位列），
    ETF/ETN 另存 `EtfClassification`（見下）。主要供顯示層使用；P2 起 signals
    pipeline 只讀 `is_financial` / ETF table 來可靠辨識商品類型與證據適用性，
    **不以分類值作為 eligibility gate**。`stocks_master.industry_name/sub_industry`
    （source_industry 的來源）仍不受本表影響——兩者平行存在，見
    docs/plans/canonical_classification/current_industry_data_flow.md。
    """
    __tablename__ = "security_classification"

    stock_id = Column(String, ForeignKey("stocks_master.stock_id"), primary_key=True)
    asset_type = Column(String(24), nullable=False)  # COMMON_STOCK/PREFERRED_STOCK/DR/REIT/INDEX_BENCHMARK/OTHER
    source_industry = Column(String, nullable=True)   # 原樣保留 stocks_master.industry_name，不覆寫

    primary_sector = Column(String(48), nullable=True)   # taxonomy.PRIMARY_SECTORS key；INDEX_BENCHMARK 為 NULL
    sub_sector = Column(String(120), nullable=True)
    secondary_sectors = Column(JSON, nullable=True)      # List[str]，Phase 1 預設空
    theme_clusters = Column(JSON, nullable=True)         # List[str]

    is_financial = Column(Boolean, default=False, nullable=False)
    is_etf = Column(Boolean, default=False, nullable=False)  # 恆為 False（ETF/ETN 走 EtfClassification）

    classification_confidence = Column(String(8), nullable=True)  # HIGH/MEDIUM/LOW；INDEX_BENCHMARK 為 NULL
    classification_reason = Column(Text, nullable=True)
    review_required = Column(Boolean, default=False, nullable=False)

    mapping_version = Column(String(16), nullable=False, default="v1")
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class EtfClassification(Base):
    """
    Phase 1 ETF / ETN taxonomy（asset_class/region/strategy/theme/tracking_index）。

    與 `SecurityClassification` 分表（§6/§7）：ETF 沒有「公司主要產業」，用獨立
    schema 避免把大量 ETF-only 欄位塞進個股分類表。
    """
    __tablename__ = "etf_classification"

    stock_id = Column(String, ForeignKey("stocks_master.stock_id"), primary_key=True)
    asset_type = Column(String(24), nullable=False)  # ETF | ETN

    asset_class = Column(String(24), nullable=False)   # taxonomy.ETF_ASSET_CLASSES
    region = Column(String(24), nullable=False)        # taxonomy.ETF_REGIONS
    strategy = Column(String(24), nullable=False)      # taxonomy.ETF_STRATEGIES
    themes = Column(JSON, nullable=True)               # List[str]
    tracking_index = Column(String(120), nullable=True)

    is_leveraged = Column(Boolean, default=False, nullable=False)
    is_inverse = Column(Boolean, default=False, nullable=False)
    is_active = Column(Boolean, default=False, nullable=False)

    classification_confidence = Column(String(8), nullable=False)
    mapping_version = Column(String(16), nullable=False, default="v1")
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    ingested_at = Column(DateTime, default=datetime.utcnow)


class SignalShadowSnapshot(Base):
    """
    Phase 2（2026-07-21）Shadow Mode 快照。

    **不是** production 資料——`app/routers/signals.py` 的公開 endpoint 與
    `signal_watch_hits` 30 日追蹤都不讀這張表。這裡只給 `run_phase2_replay.py`
    與未來的 shadow 比較報告使用，讓 Phase 2 pipeline 重構可以在完全不影響
    `signal_snapshots`（真正驅動使用者看到的訊號）的前提下累積驗證資料。

    一個 (snapshot_date, pipeline_version) 一筆；同一天可以同時有 legacy 對照組
    （若未來要存）與多個 phase2 版本並存，方便 A/B 比較。
    """
    __tablename__ = "signal_shadow_snapshots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    snapshot_date = Column(Date, nullable=False, index=True)
    pipeline_version = Column(String(24), nullable=False, default="phase2")

    # Funnel metrics（§S）+ 完整 explain trace 陣列（§R）
    funnel_metrics = Column(JSON, nullable=False)
    explain_traces = Column(JSON, nullable=False)   # List[explain_trace dict]，含每檔候選

    # 與同一天 legacy snapshot 的比較摘要（差異 stock_id 清單等），可為 None（首次跑無對照）
    comparison_summary = Column(JSON, nullable=True)

    candidate_pool_size = Column(Integer, nullable=True)
    role_survivor_count = Column(Integer, nullable=True)   # role != None 的數量
    regime_survivor_count = Column(Integer, nullable=True)

    generated_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("snapshot_date", "pipeline_version", name="uq_shadow_snapshot_date_version"),
    )


class MarketStressIndicator(Base):
    """M27 Market Regime v2：Market Stress Overlay 的原始市場指標快照。

    一天一筆，存 Family B（台灣資金／衍生品）與 C/D（全球風險／總體商品）需要的
    raw values；Family A（LOCAL_MARKET_INTERNALS）沿用既有 `market_breadth.py`
    （從 momentum frame 算，不需要另存），外資現貨流向沿用既有 `inst_stock_flow`
    （已存在，不重複存一份）。

    缺資料的欄位一律留 NULL，不可用 0 / 假中性值頂替（見
    `market_stress.py` 的「資料缺失政策」：缺值 = UNKNOWN，不是「正常」）。

    `台灣 VIX`／`美國 10 年期公債殖利率` 這兩項規格書要求的指標，經 FinMind
    資料源查證**沒有對應 dataset**（見
    docs/signals/market_regime_v2_data_audit.md），結構性缺席、永久 NULL，
    不是抓取失敗，是資料源本身不存在。
    """

    __tablename__ = "market_stress_indicators"

    trade_date = Column(Date, primary_key=True)

    # ---- Family B: TAIWAN_FLOW_AND_DERIVATIVES ----
    # 外資臺指期（TX）未平倉部位（口）；來源 TaiwanFuturesInstitutionalInvestors
    foreign_tx_long_oi = Column(Float, nullable=True)
    foreign_tx_short_oi = Column(Float, nullable=True)
    foreign_tx_net_oi = Column(Float, nullable=True)
    # TXO 全市場（不分法人別）成交量／未平倉量；來源 TaiwanOptionInstitutionalInvestors
    # 三個法人身份（外資/投信/自營）加總，非全市場含散戶，見 audit 文件說明
    txo_put_volume = Column(Float, nullable=True)
    txo_call_volume = Column(Float, nullable=True)
    txo_put_oi = Column(Float, nullable=True)
    txo_call_oi = Column(Float, nullable=True)

    # ---- Family C: GLOBAL_RISK ----
    us_vix_close = Column(Float, nullable=True)
    nasdaq_close = Column(Float, nullable=True)
    sox_close = Column(Float, nullable=True)
    # us10y_yield：結構性缺席（FinMind 無對應 dataset），欄位保留供未來資料源補上
    us10y_yield = Column(Float, nullable=True)

    # ---- Family D: MACRO_COMMODITY_RISK ----
    wti_price = Column(Float, nullable=True)
    brent_price = Column(Float, nullable=True)
    gold_price = Column(Float, nullable=True)
    usdtwd_spot = Column(Float, nullable=True)

    source = Column(JSON, nullable=True)  # 每個欄位的抓取狀態，debug 用
    ingested_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class MarketCalendarPrediction(Base):
    """台股行事曆每日隔日預測與事後結果。

    這張表和個股訊號快照分離：一筆代表一個 signal_date，預測下一個
    台股交易日。`factor_snapshot` 保留當時可見的因素，方便 UI 解釋與
    後續檢查是否有資料延遲或規則變更。
    """

    __tablename__ = "market_calendar_predictions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    signal_date = Column(Date, nullable=False, unique=True, index=True)
    target_date = Column(Date, nullable=True, index=True)

    predicted_binary = Column(String(16), nullable=False)  # 偏漲 | 偏跌
    predicted_direction = Column(String(16), nullable=True)  # 走高 | 震盪 | 走低
    predicted_return = Column(Float, nullable=True)
    predicted_return_low = Column(Float, nullable=True)
    predicted_return_high = Column(Float, nullable=True)

    confidence = Column(String(16), nullable=True)  # high | medium | low
    data_completeness = Column(Float, nullable=True)  # 0~1
    factor_snapshot = Column(JSON, nullable=True)
    explanation = Column(JSON, nullable=True)  # reasons / matched rules

    actual_binary = Column(String(16), nullable=True)
    actual_direction = Column(String(16), nullable=True)
    actual_broad = Column(String(32), nullable=True)
    actual_return = Column(Float, nullable=True)
    result_status = Column(String(16), nullable=False, default="pending")
    model_version = Column(String(32), nullable=False, default="market-calendar-v1")
    generated_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class MarketCalendarRawData(Base):
    """Append-only daily raw factor panel used by the market-calendar job.

    The daily Action adds the newly completed Taiwan session here and reads
    the recent window for feature calculation.  Historical rows are retained;
    the model window is limited in Python rather than deleting database data.
    """

    __tablename__ = "market_calendar_raw_data"

    trade_date = Column(Date, primary_key=True)
    payload = Column(JSON, nullable=False)
    source_metadata = Column(JSON, nullable=True)
    fetched_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class MarketCalendarOvernight(Base):
    """Raw overnight factors keyed by the Taiwan target session date."""

    __tablename__ = "market_calendar_overnight"

    target_date = Column(Date, primary_key=True)
    payload = Column(JSON, nullable=False)
    source_metadata = Column(JSON, nullable=True)
    fetched_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class MarketTradingCalendar(Base):
    """Authoritative Taiwan cash-market session calendar.

    The annual TWSE schedule is the baseline. ``daily_price`` remains an
    observed-data check, not the source of future holiday knowledge.
    """

    __tablename__ = "market_trading_calendar"

    id = Column(Integer, primary_key=True, autoincrement=True)
    market = Column(String(24), nullable=False, default="TW_STOCK", index=True)
    trade_date = Column(Date, nullable=False, index=True)
    status = Column(String(16), nullable=False)  # OPEN | CLOSED | UNKNOWN
    reason = Column(Text, nullable=True)
    source = Column(String(64), nullable=False)
    source_url = Column(Text, nullable=True)
    source_version = Column(String(32), nullable=True)
    observed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("market", "trade_date", name="uq_market_trading_calendar_market_date"),
    )


class MarketTradingCalendarOverride(Base):
    """Audited last-mile override for late official closure/opening notices."""

    __tablename__ = "market_trading_calendar_overrides"

    id = Column(Integer, primary_key=True, autoincrement=True)
    market = Column(String(24), nullable=False, default="TW_STOCK", index=True)
    trade_date = Column(Date, nullable=False, index=True)
    status = Column(String(16), nullable=False)  # OPEN | CLOSED
    reason = Column(Text, nullable=False)
    source = Column(String(64), nullable=False)
    source_url = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("market", "trade_date", name="uq_market_trading_calendar_override_market_date"),
    )


class ShadowVirtualPortfolio(Base):
    """
    魚尾每日模擬交易（Shadow Portfolio）Phase 1：把獨立沙盒 fishtail_backtest/ 反覆驗證過的
    v1 策略（唯一報酬顯著為正、其餘 v2/Unified/Hybrid 三套皆已證明較差並刪除）正式接進生產
    系統，用固定虛擬資金模擬每天的 BUY/ADD/SELL/HOLD 決策。

    這是目前持倉現金狀態的 singleton（每個 strategy_version 一列，例如 "v1_frozen"）；
    真正的每日決策紀錄在 `ShadowStrategyDailyDecision`（append-only），每日權益歷史在
    `ShadowPortfolioDailySnapshot`。策略版本改版（未來若有 v2）不可回頭改寫 v1_frozen 的
    歷史決策/訂單，須另開新的 strategy_version 字串。
    """
    __tablename__ = "shadow_virtual_portfolios"

    strategy_version = Column(String(32), primary_key=True)  # e.g. "v1_frozen"
    cash = Column(Float, nullable=False)
    realized_pnl_cumulative = Column(Float, nullable=False, default=0.0)
    # 2026-10：v1_frozen 改為 5 個交易週一循環；下一週第一個開盤日用當日最低價
    # 行政結算前一循環，並以同一天作為新循環起算日（見
    # shadow_portfolio.check_and_apply_cycle_reset）。cycle_start_trade_date=NULL
    # 只代表舊資料或尚未初始化的 strategy_version。
    cycle_number = Column(Integer, nullable=False, default=1, server_default="1")
    cycle_start_trade_date = Column(Date, nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class ShadowStrategyCycleArchive(Base):
    """每個策略循環的 immutable 參數快照。

    `ShadowVirtualPortfolio` 只代表目前正在跑的 singleton；這張表把每個
    cycle 使用過的參數組合獨立保存，讓歷史紀錄不會隨目前程式參數改動而漂移。
    """
    __tablename__ = "shadow_strategy_cycle_archives"

    id = Column(Integer, primary_key=True, autoincrement=True)
    strategy_version = Column(String(32), nullable=False, index=True)
    cycle_number = Column(Integer, nullable=False, index=True)
    cycle_start_trade_date = Column(Date, nullable=True)
    cycle_end_trade_date = Column(Date, nullable=True, index=True)
    status = Column(String(16), nullable=False, default="ACTIVE")  # ACTIVE | COMPLETED
    initial_capital = Column(Float, nullable=False)
    strategy_config = Column(JSON, nullable=True)
    strategy_config_hash = Column(String(64), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    completed_at = Column(DateTime, nullable=True)

    __table_args__ = (
        UniqueConstraint(
            "strategy_version", "cycle_number",
            name="uq_shadow_strategy_cycle_archive_version_number",
        ),
    )


class ShadowVirtualPosition(Base):
    """目前持倉，一檔股票（同一 strategy_version 下）一列；持有 1~2 個 lot（見
    `ShadowPositionLot`）。部位全部賣出時整列刪除，不保留空部位列。"""
    __tablename__ = "shadow_virtual_positions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    strategy_version = Column(String(32), nullable=False, index=True)
    stock_id = Column(String, nullable=False, index=True)
    stock_name = Column(String, nullable=False)
    first_seen_date = Column(Date, nullable=False)  # 對應的 P4 cohort（SignalObservation.started_signal_date）
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("strategy_version", "stock_id", name="uq_shadow_position_strategy_stock"),
    )


class ShadowPositionLot(Base):
    """每個 lot 獨立一列（v1 策略最多 2 lot／股票），不只存平均成本——方便日後拆分析「第一份
    績效 vs 加碼那份績效」。部位全數賣出時隨 Position 一起刪除（無歷史保留，成交紀錄另存於
    `ShadowStrategyOrder`）。"""
    __tablename__ = "shadow_position_lots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    position_id = Column(
        Integer, ForeignKey("shadow_virtual_positions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    entry_type = Column(String(32), nullable=False)  # EARLY_HEALTHY_PULLBACK | DEEP_PULLBACK
    # 資金來源帳本：CONTINUATION | PULLBACK | OPPORTUNITY。舊資料可為 NULL，
    # 回放/查詢時依 entry_type fallback，避免既有 production rows 需要人工回填。
    funding_bucket = Column(String(32), nullable=True)
    entry_signal_date = Column(Date, nullable=False)
    entry_execution_date = Column(Date, nullable=False)
    entry_price = Column(Float, nullable=False)
    shares = Column(Float, nullable=False)
    allocation = Column(Float, nullable=False)
    entry_day_index = Column(Integer, nullable=True)
    entry_hit_count = Column(Integer, nullable=True)
    entry_momentum = Column(Float, nullable=True)
    entry_p4_decision = Column(String(32), nullable=True)
    entry_mark_to_market_return = Column(Float, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class ShadowStrategyOrder(Base):
    """Pending order queue：策略在 T 日收盤後決定的 BUY/ADD/SELL，狀態機
    PENDING → EXECUTED（或 CANCELLED/FAILED）。`scheduled_execution_date` 優先記錄已知的
    下一個交易日；若訊號建立時下一個 session 尚未進入 `daily_price`，先保留非空 fallback，
    並在實際成交時回寫真正的交易日。執行器只信任訊號日之後第一個有行情的交易日，
    不會因週末、國定假日或連假把成交綁在下一個曆日。"""
    __tablename__ = "shadow_strategy_orders"

    id = Column(Integer, primary_key=True, autoincrement=True)
    strategy_version = Column(String(32), nullable=False, index=True)
    stock_id = Column(String, nullable=False, index=True)
    stock_name = Column(String, nullable=False)
    action = Column(String(8), nullable=False)  # BUY | ADD | SELL
    signal_date = Column(Date, nullable=False)
    scheduled_execution_date = Column(Date, nullable=False, index=True)
    status = Column(String(16), nullable=False, default="PENDING", index=True)  # PENDING|EXECUTED|CANCELLED|FAILED
    reason = Column(Text, nullable=True)
    entry_pattern = Column(String(32), nullable=True)
    units = Column(Integer, nullable=False, default=1)
    planned_amount = Column(Float, nullable=True)
    # If a full-size BUY/ADD is forced while the virtual cash ledger is short,
    # keep the estimated/actual external cash contribution required to fund it.
    cash_topup_required = Column(Float, nullable=True)
    signal_snapshot = Column(JSON, nullable=True)
    execution_price = Column(Float, nullable=True)
    executed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class ShadowStrategyDailyDecision(Base):
    """每日、每檔被評估股票的策略決策——append-only，策略改版後也不可回頭覆寫舊
    strategy_version 的歷史列（沿用 `signal_watch_completed_archives` 等既有表「不可回填/
    不可覆寫歷史」的慣例）。idempotency 靠 `(strategy_version, trade_date, stock_id)`
    唯一鍵：同一天 job 重跑時，若某股票已有紀錄就整檔跳過，不重算也不重建 order。"""
    __tablename__ = "shadow_strategy_daily_decisions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    strategy_version = Column(String(32), nullable=False, index=True)
    trade_date = Column(Date, nullable=False, index=True)
    stock_id = Column(String, nullable=False, index=True)
    stock_name = Column(String, nullable=False)
    action = Column(String(32), nullable=False)  # WATCH|BUY|ADD|HOLD|SELL|SKIPPED_PORTFOLIO_CAPACITY
    action_reason = Column(Text, nullable=True)
    entry_pattern = Column(String(32), nullable=True)
    p3_selected_today = Column(Boolean, nullable=False, default=False)
    hit_count = Column(Integer, nullable=True)
    momentum_score = Column(Float, nullable=True)
    mark_to_market_return_pct = Column(Float, nullable=True)
    p4_decision = Column(String(32), nullable=True)
    position_units = Column(Integer, nullable=True)
    actual_position_return = Column(Float, nullable=True)
    entry_score = Column(Float, nullable=True)
    scheduled_execution_date = Column(Date, nullable=True)
    # 2026-09-09（Dual-Engine 第二輪重寫）：v1_frozen 專屬的 Episode Price Metrics
    # （見 shadow_portfolio.py 的 EvidenceRow），只有 v1_frozen 會寫入，其他
    # strategy_version 維持 NULL——PART 16 要求完整保存排序資訊，方便事後回答
    # 「為什麼錢給 A 不是 B」，不需要另外查詢 daily_price 重算。
    episode_price_return_pct = Column(Float, nullable=True)
    episode_low_return_pct = Column(Float, nullable=True)
    # v1_frozen D1 Continuation evidence snapshot（只保存 signal date T 已知資料）。
    continuation_evidence_count = Column(Integer, nullable=True)
    continuation_evidence = Column(JSON, nullable=True)
    continuation_eligible = Column(Boolean, nullable=True)
    continuation_rank = Column(Integer, nullable=True)
    continuation_skip_reason = Column(String(64), nullable=True)
    continuation_phase = Column(String(32), nullable=True)
    # Estimated external cash needed to keep a full 100,000-unit entry.
    cash_topup_required = Column(Float, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "strategy_version", "trade_date", "stock_id", name="uq_shadow_decision_strategy_date_stock"
        ),
    )


class ShadowPortfolioDailySnapshot(Base):
    """每日 portfolio 權益快照，equity curve 的資料來源。UPSERT-by-(strategy_version,
    trade_date)——這是可重算覆寫的衍生聚合值，不是決策紀錄本身，沿用 `SignalSnapshot`
    的 UPSERT-by-date 慣例（跟 `ShadowStrategyDailyDecision` 的 append-only 規則不同）。"""
    __tablename__ = "shadow_portfolio_daily_snapshots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    strategy_version = Column(String(32), nullable=False, index=True)
    trade_date = Column(Date, nullable=False, index=True)
    cash = Column(Float, nullable=False)
    invested_cost = Column(Float, nullable=False)
    market_value = Column(Float, nullable=True)
    total_equity = Column(Float, nullable=False)
    total_return_pct = Column(Float, nullable=False)
    realized_pnl = Column(Float, nullable=False)
    unrealized_pnl = Column(Float, nullable=True)
    position_count = Column(Integer, nullable=False)
    total_units = Column(Integer, nullable=False)
    pending_buy_count = Column(Integer, nullable=False, default=0)
    pending_sell_count = Column(Integer, nullable=False, default=0)
    # Current outstanding external cash contribution, including forced pending
    # BUY/ADD orders and an already negative virtual cash balance.
    cash_topup_required = Column(Float, nullable=False, default=0.0)
    # 當日所屬循環的 immutable 策略參數，供歷史區回看；不是讀目前 live config。
    cycle_number = Column(Integer, nullable=True, index=True)
    strategy_config = Column(JSON, nullable=True)
    strategy_config_hash = Column(String(64), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("strategy_version", "trade_date", name="uq_shadow_snapshot_strategy_date"),
    )


class ShadowCompletedTrade(Base):
    """每一筆已平倉交易的永久紀錄——**不受 35 交易日循環強制重置影響**（見
    `shadow_portfolio.check_and_apply_cycle_reset`）。一列 = 一個 lot 平倉（同一天
    賣出 2 個 lot 的部位會產生 2 列，比照沙盒 fishtail_backtest/backtest/portfolio.py
    的 `ClosedTrade` 語意，每個 lot 的績效各自可查、可分析「第一份 vs 加碼那份」）。

    跟 `ShadowVirtualPosition`／`ShadowPositionLot`（目前部位，循環重置時會被清空）
    的關係，比照既有 `signal_watch_hits`（目前追蹤中，會被清）vs
    `signal_watch_completed_archives`（永久保存）的既有分離慣例。
    """
    __tablename__ = "shadow_completed_trades"

    id = Column(Integer, primary_key=True, autoincrement=True)
    strategy_version = Column(String(32), nullable=False, index=True)
    cycle_number = Column(Integer, nullable=False, index=True)  # 屬於第幾個 5 交易週循環

    stock_id = Column(String, nullable=False, index=True)
    stock_name = Column(String, nullable=False)

    entry_type = Column(String(32), nullable=False)  # EARLY_HEALTHY_PULLBACK | DEEP_PULLBACK
    funding_bucket = Column(String(32), nullable=True)
    entry_signal_date = Column(Date, nullable=False)
    entry_execution_date = Column(Date, nullable=False)
    entry_price = Column(Float, nullable=False)
    # 買進當下的股票數字（來自 ShadowPositionLot 既有的 entry_* 欄位，原樣搬過來）
    entry_day_index = Column(Integer, nullable=True)
    entry_hit_count = Column(Integer, nullable=True)
    entry_momentum = Column(Float, nullable=True)
    entry_p4_decision = Column(String(32), nullable=True)
    entry_mark_to_market_return = Column(Float, nullable=True)

    # CYCLE_RESET：5 交易週循環結束後，下一週第一個開盤日用當日最低價行政平倉
    # （見 check_and_apply_cycle_reset）；不是策略訊號觸發的正常出場，
    # exit_execution_date 就是行政結算當天（不等 T+1）
    exit_reason = Column(String(32), nullable=False)
    exit_signal_date = Column(Date, nullable=False)
    exit_execution_date = Column(Date, nullable=False)
    exit_price = Column(Float, nullable=False)

    shares = Column(Float, nullable=False)
    allocation = Column(Float, nullable=False)
    realized_pnl = Column(Float, nullable=False)
    realized_return_pct = Column(Float, nullable=False)
    holding_days = Column(Integer, nullable=False)

    # 賣出當天是否同時有 BUY/ADD 成交（換股）
    followed_by_rotation = Column(Boolean, nullable=False, default=False)

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class ShadowMissedCandidate(Base):
    """FORWARD_V1_202609（無 Rotation）專用：append-only 記錄所有因為滿倉/現金不足/單檔
    曝險上限而沒有買進的候選（見 shadow_portfolio.STRATEGY_PARAMS_BY_VERSION 的
    `granular_skip_reasons` 旗標，只有它啟用的策略版本才會寫入這張表）。

    **刻意不存任何「事後 N 日報酬」欄位**——這張表本身是 append-only 的決策當下快照，
    事後歸因（5 日/10 日/最大報酬、後續是否被 P4 停止）一律在報告產生時用
    `trade_date`/`stock_id` join `daily_price`/`signal_observations` 現算，不回頭 UPDATE
    這張表，避免任何「append-only 表卻需要事後補值」的兩難。
    """
    __tablename__ = "shadow_missed_candidates"

    id = Column(Integer, primary_key=True, autoincrement=True)
    strategy_version = Column(String(32), nullable=False, index=True)
    trade_date = Column(Date, nullable=False, index=True)
    stock_id = Column(String, nullable=False, index=True)
    stock_name = Column(String, nullable=False)
    entry_pattern = Column(String(32), nullable=True)
    entry_score = Column(Float, nullable=True)
    skip_reason = Column(String(32), nullable=False)  # SKIP_PORTFOLIO_FULL | SKIP_INSUFFICIENT_CASH | SKIP_POSITION_EXPOSURE_LIMIT
    portfolio_snapshot = Column(JSON, nullable=True)  # {cash, position_count, equity} 決策當下狀態
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "strategy_version", "trade_date", "stock_id", name="uq_shadow_missed_strategy_date_stock"
        ),
    )


class ShadowWinnerTracking(Base):
    """FORWARD_V1_202609 專用：純觀察，**決策引擎完全不讀這張表**（見 spec Part 20/49，
    「Winner 只觀察、不管理」）。任一持倉首次 `actual_position_return >= +10%` 之後，
    只要部位還開著，每個交易日 UPSERT 一列，記錄它後續怎麼走——為未來研究 Winner
    Rotation/Trailing 累積真正 out-of-sample 的資料，這一輪本身不使用這些資料做任何決策。
    """
    __tablename__ = "shadow_winner_tracking"

    id = Column(Integer, primary_key=True, autoincrement=True)
    strategy_version = Column(String(32), nullable=False, index=True)
    stock_id = Column(String, nullable=False, index=True)
    first_seen_date = Column(Date, nullable=False)  # 對應 ShadowVirtualPosition.first_seen_date，區分同股票不同輪
    trade_date = Column(Date, nullable=False, index=True)

    winner_10_first_date = Column(Date, nullable=False)  # 這個部位第一次達到 +10% 的日期，之後每天原樣帶著
    current_actual_return = Column(Float, nullable=False)
    highest_actual_return = Column(Float, nullable=False)
    drawdown_from_peak_pct = Column(Float, nullable=False)
    momentum_score = Column(Float, nullable=True)
    p4_decision = Column(String(32), nullable=True)
    tracking_return = Column(Float, nullable=True)  # mark_to_market_return_pct，供對照參考用

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "strategy_version", "stock_id", "first_seen_date", "trade_date",
            name="uq_shadow_winner_strategy_stock_first_seen_date",
        ),
    )


class ShadowRepairRun(Base):
    """A whole-strategy live-repair experiment.

    This is deliberately separate from ``strategy_version``.  A repair run
    starts at an incident's decision date, compares the old and repaired
    strategy from the same checkpoint, and remains immutable after its cycle
    is archived.
    """
    __tablename__ = "shadow_repair_runs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    run_key = Column(String(64), nullable=False, unique=True, index=True)
    title = Column(String(200), nullable=False)
    baseline_strategy_version = Column(String(64), nullable=False)
    candidate_strategy_version = Column(String(64), nullable=False)
    anchor_trade_date = Column(Date, nullable=False, index=True)
    cycle_number = Column(Integer, nullable=True)
    status = Column(String(32), nullable=False, default="ACTIVE")  # ACTIVE | ARCHIVED
    initial_capital = Column(Float, nullable=False)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    archived_at = Column(DateTime, nullable=True)


class ShadowRepairRevision(Base):
    """Append-only strategy change log for a repair run."""
    __tablename__ = "shadow_repair_revisions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(Integer, nullable=False, index=True)
    revision_no = Column(Integer, nullable=False)
    effective_trade_date = Column(Date, nullable=False, index=True)
    effective_execution_date = Column(Date, nullable=True)
    title = Column(String(200), nullable=False)
    trigger_stock_id = Column(String, nullable=True)
    trigger_stock_name = Column(String, nullable=True)
    reason = Column(Text, nullable=False)
    before_strategy_label = Column(String(200), nullable=False)
    after_strategy_label = Column(String(200), nullable=False)
    before_config = Column(JSON, nullable=True)
    after_config = Column(JSON, nullable=True)
    before_commit_sha = Column(String(64), nullable=True)
    after_commit_sha = Column(String(64), nullable=True)
    impact_scope = Column(String(32), nullable=False, default="WHOLE_STRATEGY")
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("run_id", "revision_no", name="uq_shadow_repair_revision_no"),
    )


class ShadowRepairDecisionDiff(Base):
    """One stock/day old-vs-repaired decision comparison, kept forever."""
    __tablename__ = "shadow_repair_decision_diffs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(Integer, nullable=False, index=True)
    revision_id = Column(Integer, nullable=True, index=True)
    trade_date = Column(Date, nullable=False, index=True)
    stock_id = Column(String, nullable=False, index=True)
    stock_name = Column(String, nullable=False)
    baseline_action = Column(String(32), nullable=True)
    candidate_action = Column(String(32), nullable=True)
    baseline_reason = Column(Text, nullable=True)
    candidate_reason = Column(Text, nullable=True)
    baseline_entry_pattern = Column(String(64), nullable=True)
    candidate_entry_pattern = Column(String(64), nullable=True)
    baseline_position_units = Column(Integer, nullable=True)
    candidate_position_units = Column(Integer, nullable=True)
    baseline_cash = Column(Float, nullable=True)
    candidate_cash = Column(Float, nullable=True)
    baseline_topup_required = Column(Float, nullable=True)
    candidate_topup_required = Column(Float, nullable=True)
    difference_type = Column(String(32), nullable=False)  # ACTION | POSITION | CASH | TOPUP | NONE
    details = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "run_id", "trade_date", "stock_id", name="uq_shadow_repair_diff_run_date_stock"
        ),
    )


class ShadowRepairDailyState(Base):
    """Full old/new portfolio state at each repair-run trading date."""
    __tablename__ = "shadow_repair_daily_states"

    id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(Integer, nullable=False, index=True)
    revision_id = Column(Integer, nullable=True, index=True)
    trade_date = Column(Date, nullable=False, index=True)
    track = Column(String(16), nullable=False)  # BASELINE | CANDIDATE
    cash = Column(Float, nullable=False)
    invested_cost = Column(Float, nullable=False)
    market_value = Column(Float, nullable=True)
    total_equity = Column(Float, nullable=False)
    total_return_pct = Column(Float, nullable=False)
    cash_topup_required = Column(Float, nullable=False, default=0.0)
    position_count = Column(Integer, nullable=False, default=0)
    total_units = Column(Integer, nullable=False, default=0)
    positions = Column(JSON, nullable=True)
    executed_orders = Column(JSON, nullable=True)
    pending_orders = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("run_id", "trade_date", "track", name="uq_shadow_repair_state_run_date_track"),
    )


class ShadowRepairCycleArchive(Base):
    """Immutable cycle-end summary for the live-repair experiment."""
    __tablename__ = "shadow_repair_cycle_archives"

    id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(Integer, nullable=False, index=True)
    cycle_number = Column(Integer, nullable=False)
    start_trade_date = Column(Date, nullable=False)
    end_trade_date = Column(Date, nullable=False)
    baseline_final_equity = Column(Float, nullable=True)
    candidate_final_equity = Column(Float, nullable=True)
    baseline_return_pct = Column(Float, nullable=True)
    candidate_return_pct = Column(Float, nullable=True)
    return_delta_pct = Column(Float, nullable=True)
    revision_count = Column(Integer, nullable=False, default=0)
    summary = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("run_id", "cycle_number", name="uq_shadow_repair_archive_run_cycle"),
    )
