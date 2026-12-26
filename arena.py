"""Shared presentation for the black and yellow edition."""

from html import escape
from pathlib import Path
import streamlit as st
import json

GOLD = "#ffdc19"
PALETTE = [GOLD, "#e9ebf2", "#ffa056", "#949eff", "#55d8b8", "#fc889b", "#9ca3af"]
TITLES = {
    "Table": "League standings",
    "Team profile": "Team profile",
    "Match predictor": "Match predictor",
    "Season race": "Season race",
    "Home advantage": "Home advantage",
    "Backtest": "Model backtest",
    "Data health": "Data health",
}


def theme():
    st.html(Path(__file__).with_name("arena.css"))
    st.sidebar.markdown(
        '<div class="logo"><i></i>MATCH<b>DAY</b></div>', unsafe_allow_html=True
    )


def hero(page, l, y, day):
    first, last = TITLES[page].rsplit(" ", 1)
    sub = f"{y}/{str(y+1)[2:]} &nbsp; / &nbsp; Matchday {day:02d} of 34"
    if page in ["Home advantage", "Data health"]:
        sub = "2010/11 to 2025/26"
    if page == "Backtest":
        sub = "Test period &nbsp; / &nbsp; 2019/20 to 2025/26"
    league = (
        "Both divisions"
        if page == "Data health"
        else ("Bundesliga" if l == "bl1" else "2. Bundesliga")
    )
    st.markdown(
        f"""<div class="arena"><div class="eyeline">Germany &nbsp; / &nbsp; {league}</div><h1>{first} <em>{last}</em></h1><div class="tiny">{sub}</div>
<svg aria-hidden="true" viewBox="0 0 360 250" fill="none" stroke="#ffdc19" stroke-width="1.6"><g opacity=".3"><rect x="10" y="10" width="340" height="230"/><path d="M180 10V240M10 59H65V191H10M350 59H295V191H350M10 93H32V157H10M350 93H328V157H350"/><circle cx="180" cy="125" r="35"/></g>
<path class="dash" d="M70 190L167 65L255 133Z" opacity=".75"/><g stroke-width="3"><circle cx="70" cy="190" r="9"/><circle cx="167" cy="65" r="9"/><circle cx="255" cy="133" r="9"/></g><g class="ball"><circle r="18" fill="#ffdc19" opacity=".17"/><circle r="6" fill="white"/></g></svg></div>""",
        unsafe_allow_html=True,
    )


def plot(fig, height=365):
    fig.update_layout(
        height=height,
        paper_bgcolor="#151619",
        plot_bgcolor="#151619",
        font=dict(color="#e8e9ec"),
        margin=dict(l=30, r=26, t=38, b=35),
        legend=dict(orientation="h", y=-0.24),
        colorway=PALETTE,
    )
    fig.update_xaxes(gridcolor="#292b30", zeroline=False)
    fig.update_yaxes(gridcolor="#292b30", zeroline=False)
    st.plotly_chart(fig, theme=None, width="stretch", config={"displaylogo": False})


def bars(p):
    st.markdown(
        f'<div class="track"><i style="width:{p*100:.4f}%"></i></div>',
        unsafe_allow_html=True,
    )


def board(table, v):
    title = escape(table.Team.iloc[0])
    st.markdown(
        '<div class="tiles">'
        + "".join(
            f'<div class="tile"><span class="tiny">{label}</span><strong>{value}</strong></div>'
            for label, value in [
                ("League leader", title),
                ("Leader points", int(table.Points.iloc[0])),
                ("Total goals", int(table.GF.sum())),
            ]
        )
        + "</div>",
        unsafe_allow_html=True,
    )
    st.caption(
        "Form shows the last five matches, oldest to newest. W = win, D = draw, L = loss."
    )
    rows = []
    for i, r in table.iterrows():
        pts = v.loc[v.Team == r.Team, "pts"]
        form = "".join(
            '<span class="formmark '
            + {0: "loss", 1: "draw", 3: "win"}[x]
            + '">'
            + {0: "L", 1: "D", 3: "W"}[x]
            + "</span>"
            for x in pts.tail(5)
        )
        cells = [
            str(i + 1).zfill(2),
            escape(r.Team),
            r.Played,
            *[(pts == x).sum() for x in (3, 1, 0)],
            r.GF,
            r.GA,
            f"{int(r.GD):+}",
            form,
            r.Points,
        ]
        rows.append(
            f'<tr style="--delay:{i*24}ms">'
            + "".join(f"<td>{x}</td>" for x in cells)
            + "</tr>"
        )
    st.markdown(
        '<div class="board"><table><thead><tr>'
        + "".join(
            f"<th>{x}</th>"
            for x in ["#", "CLUB", "P", "W", "D", "L", "GF", "GA", "GD", "FORM", "PTS"]
        )
        + "</tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table></div>",
        unsafe_allow_html=True,
    )


def replay_html(s, field, clubs):
    values = s.pivot(index="as_of_matchday", columns="Team", values=field).sort_index()[
        clubs
    ]
    data = json.dumps((values * 100).round(2).values.tolist(), allow_nan=False)
    rows = "".join(
        f"<section><label>{escape(c)}</label><output></output><div><i></i></div></section>"
        for c in clubs
    )
    return (
        """<!doctype html><html lang="en"><meta charset="utf-8"><style>
    *{box-sizing:border-box}body{margin:0;padding:18px;background:#151619;color:#fafafa;font:600 14px Arial;border-radius:14px}
    section{display:grid;grid-template-columns:1fr auto;gap:8px;height:58px;align-content:start}
    section div{grid-column:1/3;background:#313238;height:11px;border-radius:4px;overflow:hidden}
    i{display:block;height:100%;width:0;background:linear-gradient(90deg,#f4ab00,#ffdc19);transition:width .46s ease}
    output{color:#ffdc19;font-variant-numeric:tabular-nums}
    footer{display:flex;gap:12px;align-items:center}button{border:none;background:#ffdc19;border-radius:7px;color:#111;cursor:pointer;font:800 14px Arial;padding:11px 15px;min-width:80px}
    input{flex:1;accent-color:#ffdc19;min-width:40px}b{min-width:74px;text-align:right}
    @media(prefers-reduced-motion:reduce){i{transition:none}}
    </style>"""
        + rows
        + """<footer><button type="button">▶ Play</button><input aria-label="Replay matchday" type="range" min="1" max="34" value="1"><b></b></footer>
    <script>
    const days="""
        + data
        + """,slider=document.querySelector('input'),button=document.querySelector('button');
    let timer=null;
    function render(){
      const r=Number(slider.value); document.querySelector('b').textContent='Round '+r;
      document.querySelectorAll('section').forEach((el,j)=>{
        let pct=days[r-1][j];
        el.querySelector('i').style.width=pct+'%';
        el.querySelector('output').textContent=pct.toFixed(2)+'%';
      });
    }
    function stop(){clearInterval(timer);timer=null;button.textContent='▶ Play'}
    button.onclick=()=>{
      if(timer){stop();return}
      if(+slider.value===34){slider.value=1;render()}
      button.textContent='Pause';
      timer=setInterval(()=>{slider.value=+slider.value+1;render();if(+slider.value===34)stop()},650);
    };
    slider.oninput=()=>{stop();render()};render();
    </script></html>"""
    )


def replay(s, field, clubs):
    from streamlit.components.v1 import html

    html(replay_html(s, field, clubs), height=90 + 58 * len(clubs))
