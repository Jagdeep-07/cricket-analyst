import time
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from google import genai

load_dotenv()  # puts the key from .env where genai can find it

MODEL = "gemini-3.1-flash-lite"
QUESTIONS = ["Who hit the most sixes?", "How many runs came off Starc?", "What was the weather?"]
CALLS = {0: "no run", 1: "one run", 4: "FOUR", 6: "SIX"}

st.set_page_config(page_title="Cricket Analyst", page_icon="🏏")
st.html(Path("style.css"))

# text, not number: 0.6 is over 0 ball 6, not a decimal
df = pd.read_csv("match.csv", dtype={"ball": str})
df["over"] = df["ball"].str.split(".").str[0]
df["total"] = df["runs_off_bat"] + df["extras"]
batters = df.groupby("striker")["runs_off_bat"].sum().sort_values(ascending=False)


# --- Facts: Python counts, so Gemini never has to ---
facts = {
    "Top scorer": f"{batters.idxmax()} with {batters.max()} runs",
    "Runs per batter": batters.to_dict(),
    "Team total": int(df["total"].sum()),
    "Extras": int(df["extras"].sum()),
    "Fours per batter": df[df["runs_off_bat"] == 4].groupby("striker").size().to_dict(),
    "Sixes per batter": df[df["runs_off_bat"] == 6].groupby("striker").size().to_dict(),
    "Runs off the bat per bowler": df.groupby("bowler")["runs_off_bat"].sum().to_dict(),
}
facts_text = "\n".join(f"- {name}: {value}" for name, value in facts.items())


@st.cache_data(show_spinner=False)  # same prompt = saved answer, no second API call
def ask_gemini(prompt):
    client = genai.Client()
    return client.interactions.create(model=MODEL, input=prompt).output_text


def show_answer(prompt):
    try:
        with st.spinner("Gemini is reading the facts"):
            st.markdown(ask_gemini(prompt))
    except Exception:  # the scoreboard should survive a missing key or a used-up quota
        st.warning("Gemini can't answer right now. The scoreboard still works. Try again in a minute.")


# --- Scoreboard ---
def ball_html(position, row, n):
    if position >= n:
        return '<div class="ball waiting"></div>'
    look = "ball"
    if row["runs_off_bat"] >= 4:
        look += " boundary"
    if position == n - 1:
        look += " now"
    label = row["runs_off_bat"]
    if row["extras"]:
        label = f"{label or ''}+{row['extras']}"  # an extra shows +1, not 0+1
    return f'<div class="{look}">{label}</div>'


def comment_html(row):
    call = CALLS.get(row["runs_off_bat"], f"{row['runs_off_bat']} runs")
    if row["extras"]:
        extra = f"{row['extras']} extra"
        call = f"{call} + {extra}" if row["runs_off_bat"] else extra
    return f'<div class="comment"><span class="where">{row["ball"]}</span>{row["bowler"]} to {row["striker"]}: <b>{call}</b></div>'


def board_html(n):
    seen = df.head(n)
    overs = ""
    for _, balls in df.groupby("over", sort=False):
        circles = "".join(ball_html(i, row, n) for i, row in balls.iterrows())
        overs += f'<div class="over"><div class="bowler">{balls["bowler"].iloc[0]} bowling</div><div class="balls">{circles}</div></div>'

    bars = ""
    for name in batters.index:
        runs = seen.loc[seen["striker"] == name, "runs_off_bat"].sum()
        width = runs / batters.max() * 85  # leaves room for the number after the bar
        bars += f'<div class="batter"><div>{name}</div><div class="line"><div class="bar" style="width:{width}%"></div><div class="runs">{runs}</div></div></div>'

    unit = "ball" if n == 1 else "balls"
    return f"""
    <div class="board">
      <div><div class="score">{seen["total"].sum()}</div><div class="after">runs after {n} {unit}</div></div>
      <div>{overs}</div>
    </div>
    {comment_html(seen.iloc[-1])}
    <div class="batters">{bars}</div>"""


def rewind_to_end():
    st.session_state.ball = len(df)


st.title("Cricket Analyst")
st.write("Python counts every ball. Gemini answers your questions using only those counts.")

board = st.empty()
slider_col, play_col = st.columns([4, 1], vertical_alignment="bottom")
n = slider_col.slider("Go to ball", 1, len(df), len(df), key="ball")
play = play_col.button("Replay", on_click=rewind_to_end, width="stretch")

if play:
    for step in range(1, len(df) + 1):
        board.html(board_html(step))
        time.sleep(0.9)  # long enough to read the commentary
board.html(board_html(n))
st.caption("Blue is a four or a six. +1 is an extra. This is a small sample match.")


# --- Ask ---
def use_question(text):
    st.session_state.question = text


st.header("Ask about the match")
question = st.text_input("Your question", key="question", max_chars=200, placeholder="Who scored the most runs?")
for col, text in zip(st.columns(len(QUESTIONS)), QUESTIONS):
    col.button(text, on_click=use_question, args=(text,), width="stretch")

if question:
    show_answer(f"""Answer using ONLY these facts.
Facts:
{facts_text}
If the answer is not in the facts, say "I don't have that data."
Question: {question}
""")

with st.expander("See the facts Gemini gets"):
    st.write("This is everything Gemini knows about the match. If the answer isn't here, it has to say so.")
    st.code(facts_text, language=None, wrap_lines=True)


# --- Report ---
st.header("Match report")
if st.button("Write the report", type="primary"):
    st.session_state.report = True  # keeps the report on screen after the next click

if st.session_state.get("report"):
    show_answer(f"""Write a 2-sentence cricket match report.
Facts:
{facts_text}
Use ONLY these facts. Do not add opinions or guesses.
""")

st.divider()
st.write("Built by Jagdeep with Python, Pandas, Streamlit and Gemini. [See the code on GitHub](https://github.com/Jagdeep-07/cricket-analyst)")
