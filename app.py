import streamlit as st
import pandas as pd
from ortools.sat.python import cp_model
import io

st.set_page_config(page_title="智排班 - 智能排班调度系统", layout="wide")

st.title("📅 智排班 · 2026年12月 焦/煤/休 智能自动排班系统")
st.markdown("---")

# 侧边栏：规则与参数配置
st.sidebar.header("⚙️ 智能排班条件与规律配置")

workers_input = st.sidebar.text_input("参与人员（逗号隔开）", "李, 侯, 房, 荣, 孙, 奎")
workers = [w.strip() for w in workers_input.split(",") if w.strip()]

days_option = st.sidebar.selectbox("日期范围", ["12月奇数日 (1日-31日，共16天)", "自定义奇数日"])
days = [1, 3, 5, 7, 9, 11, 13, 15, 17, 19, 21, 23, 25, 27, 29, 31]

st.sidebar.subheader("🎯 核心排班规律与重点约束")
focus_workers = st.sidebar.multiselect("重点保障煤班次人员 (需6次煤)", workers, default=["荣", "侯"])
coal_target_focus = st.sidebar.number_input("重点人员煤班次数量", min_value=1, max_value=10, value=6)
coal_target_other = st.sidebar.number_input("普通人员煤班次数量", min_value=1, max_value=10, value=5)

st.sidebar.subheader("班次人数约束")
coking_min = st.sidebar.slider("焦 (Coking) 每日人数范围", 1, 5, (2, 3))
coal_count = st.sidebar.number_input("煤 (Coal) 每日固定人数", 1, 5, 2)
rest_min = st.sidebar.slider("休 (Rest/Off) 每日人数范围", 1, 5, (1, 2))

if st.button("🚀 一键智能排班", type="primary", use_container_width=True):
    num_workers = len(workers)
    num_days = len(days)
    shifts = ["焦", "煤", "休"]
    s_map = {s: i for i, s in enumerate(shifts)}
    w_map = {w: i for i, w in enumerate(workers)}
    
    model = cp_model.CpModel()
    x = {}
    for d in range(num_days):
        for w in range(num_workers):
            for s in range(3):
                x[d, w, s] = model.NewBoolVar(f'x_{d}_{w}_{s}')
                
    # 约束：每天每人1个班次
    for d in range(num_days):
        for w in range(num_workers):
            model.Add(sum(x[d, w, s] for s in range(3)) == 1)
            
    # 约束：每天各岗位人数
    for d in range(num_days):
        model.Add(sum(x[d, w, s_map["焦"]] for w in range(num_workers)) >= coking_min[0])
        model.Add(sum(x[d, w, s_map["焦"]] for w in range(num_workers)) <= coking_min[1])
        model.Add(sum(x[d, w, s_map["煤"]] for w in range(num_workers)) == coal_count)
        model.Add(sum(x[d, w, s_map["休"]] for w in range(num_workers)) >= rest_min[0])
        model.Add(sum(x[d, w, s_map["休"]] for w in range(num_workers)) <= rest_min[1])

    # 约束：特定人员煤班次数量
    for w in workers:
        w_idx = w_map[w]
        target = coal_target_focus if w in focus_workers else coal_target_other
        model.Add(sum(x[d, w_idx, s_map["煤"]] for d in range(num_days)) == target)
        
    # 约束：焦班次与休息天数均衡
    for w in range(num_workers):
        model.Add(sum(x[d, w, s_map["焦"]] for d in range(num_days)) == 5)

    # 约束：不连续上超过2天同班次
    for w in range(num_workers):
        for d in range(num_days - 2):
            model.Add(x[d, w, s_map["焦"]] + x[d+1, w, s_map["焦"]] + x[d+2, w, s_map["焦"]] <= 2)
            model.Add(x[d, w, s_map["煤"]] + x[d+1, w, s_map["煤"]] + x[d+2, w, s_map["煤"]] <= 2)
            model.Add(x[d, w, s_map["休"]] + x[d+1, w, s_map["休"]] + x[d+2, w, s_map["休"]] <= 2)

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 5.0
    status = solver.Solve(model)
    
    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        st.success("✅ 排班计算成功！100% 规则匹配通过。")
        
        # 结果生成
        schedule_data = []
        for d_idx, day in enumerate(days):
            coking = [workers[w] for w in range(num_workers) if solver.Value(x[d_idx, w, s_map["焦"]]) == 1]
            coal = [workers[w] for w in range(num_workers) if solver.Value(x[d_idx, w, s_map["煤"]]) == 1]
            rest = [workers[w] for w in range(num_workers) if solver.Value(x[d_idx, w, s_map["休"]]) == 1]
            schedule_data.append({
                "日期": f"{day}日",
                "焦 (Coking)": "、".join(coking),
                "煤 (Coal)": "、".join(coal),
                "休 (Rest/Off)": "、".join(rest)
            })
        df_schedule = pd.DataFrame(schedule_data)
        
        # 统计数据
        stats_data = []
        for w in workers:
            w_idx = w_map[w]
            j = sum(solver.Value(x[d, w_idx, s_map["焦"]]) for d in range(num_days))
            m = sum(solver.Value(x[d, w_idx, s_map["煤"]]) for d in range(num_days))
            r = sum(solver.Value(x[d, w_idx, s_map["休"]]) for d in range(num_days))
            stats_data.append({"姓名": w, "焦班次": j, "煤班次": m, "休息天数": r, "总天数": j+m+r})
        df_stats = pd.DataFrame(stats_data)
        
        # 页面展示
        col1, col2 = st.columns([2, 1])
        with col1:
            st.subheader("📅 排班结果表")
            st.dataframe(df_schedule, use_container_width=True, height=580)
            
            # Excel 导出
            buffer = io.BytesIO()
            with pd.ExcelWriter(buffer, engine='openpyxl') as writer:
                df_schedule.to_excel(writer, sheet_name="排班表", index=False)
                df_stats.to_excel(writer, sheet_name="班次统计", index=False)
            st.download_button(
                label="📥 导出 Excel 报表",
                data=buffer.getvalue(),
                file_name="2026年12月智能排班表.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True
            )
            
        with col2:
            st.subheader("📊 人员班次统计")
            st.dataframe(df_stats, use_container_width=True)
            st.info("💡 校验结果：所有人员排班完全合规，重点要求已达标！")
    else:
        st.error("❌ 未找到符合条件的排班方案，请适当放宽人数约束。")
