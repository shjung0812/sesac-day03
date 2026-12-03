import calendar
import html
import sqlite3
from contextlib import contextmanager
from datetime import date
from pathlib import Path

import streamlit as st


APP_DIR = Path(__file__).resolve().parent
DB_PATH = APP_DIR / "todos.db"
KOREAN_WEEKDAYS = ("월", "화", "수", "목", "금", "토", "일")
CALENDAR_WEEKDAYS = ("일", "월", "화", "수", "목", "금", "토")

st.set_page_config(page_title="할 일", layout="wide")


@contextmanager
def get_connection():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_database():
    with get_connection() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS todos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                due_date TEXT NOT NULL,
                completed INTEGER NOT NULL DEFAULT 0
            )
            """
        )


def fetch_todos(due_date=None):
    with get_connection() as connection:
        if due_date is None:
            rows = connection.execute(
                "SELECT id, title, due_date, completed FROM todos ORDER BY id"
            ).fetchall()
        else:
            rows = connection.execute(
                """
                SELECT id, title, due_date, completed
                FROM todos
                WHERE due_date = ?
                ORDER BY id
                """,
                (due_date.isoformat(),),
            ).fetchall()
    return rows


def set_notice(message, level="success"):
    st.session_state["notice"] = (level, message)


def add_todo():
    title = st.session_state.get("add_title", "").strip()
    if not title:
        st.session_state["add_error"] = "할 일 제목을 적어 주세요."
        return

    due_date = st.session_state["add_due_date"]
    with get_connection() as connection:
        connection.execute(
            "INSERT INTO todos (title, due_date) VALUES (?, ?)",
            (title, due_date.isoformat()),
        )

    st.session_state["selected_date"] = due_date
    st.session_state["calendar_month"] = due_date.replace(day=1)
    st.session_state["add_due_date"] = due_date
    st.session_state["add_title"] = ""
    st.session_state["add_error"] = ""
    set_notice("할 일을 추가했습니다.")


def select_date(selected):
    st.session_state["selected_date"] = selected
    st.session_state["calendar_month"] = selected.replace(day=1)
    st.session_state["add_due_date"] = selected


def shift_month(offset):
    selected = st.session_state["selected_date"]
    visible = st.session_state["calendar_month"]
    month_index = visible.year * 12 + visible.month - 1 + offset
    year, month_zero_based = divmod(month_index, 12)
    month = month_zero_based + 1
    new_month = date(year, month, 1)
    day = min(selected.day, calendar.monthrange(year, month)[1])
    new_selected = date(year, month, day)

    st.session_state["calendar_month"] = new_month
    st.session_state["selected_date"] = new_selected
    st.session_state["add_due_date"] = new_selected


def go_to_today():
    today = date.today()
    st.session_state["calendar_month"] = today.replace(day=1)
    st.session_state["selected_date"] = today
    st.session_state["add_due_date"] = today


def toggle_todo(todo_id):
    completed = int(st.session_state[f"todo_done_{todo_id}"])
    with get_connection() as connection:
        connection.execute(
            "UPDATE todos SET completed = ? WHERE id = ?", (completed, todo_id)
        )


def open_edit(todo_id, title, due_date):
    st.session_state["edit_id"] = todo_id
    st.session_state[f"edit_title_{todo_id}"] = title
    st.session_state[f"edit_date_{todo_id}"] = date.fromisoformat(due_date)
    st.session_state["edit_error"] = ""


def close_edit():
    st.session_state["edit_id"] = None
    st.session_state["edit_error"] = ""


def save_edit(todo_id):
    title_key = f"edit_title_{todo_id}"
    date_key = f"edit_date_{todo_id}"
    title = st.session_state.get(title_key, "").strip()
    if not title:
        st.session_state["edit_error"] = "할 일 제목을 적어 주세요."
        return

    due_date = st.session_state[date_key]
    with get_connection() as connection:
        connection.execute(
            "UPDATE todos SET title = ?, due_date = ? WHERE id = ?",
            (title, due_date.isoformat(), todo_id),
        )

    st.session_state["selected_date"] = due_date
    st.session_state["calendar_month"] = due_date.replace(day=1)
    st.session_state["add_due_date"] = due_date
    st.session_state["edit_id"] = None
    st.session_state["edit_error"] = ""
    set_notice("할 일을 수정했습니다.")


def open_delete(todo_id):
    st.session_state["delete_id"] = todo_id


def close_delete():
    st.session_state["delete_id"] = None


def confirm_delete(todo_id):
    with get_connection() as connection:
        connection.execute("DELETE FROM todos WHERE id = ?", (todo_id,))
    st.session_state["delete_id"] = None
    set_notice("할 일을 삭제했습니다.")


@st.dialog("할 일 수정")
def edit_dialog(todo):
    todo_id = todo["id"]
    with st.form(f"edit_form_{todo_id}"):
        st.text_input("할 일 제목", key=f"edit_title_{todo_id}")
        st.date_input("마감 날짜", key=f"edit_date_{todo_id}")
        save_col, cancel_col = st.columns(2)
        with save_col:
            save_clicked = st.form_submit_button(
                "저장", type="primary", use_container_width=True
            )
        with cancel_col:
            cancel_clicked = st.form_submit_button("취소", use_container_width=True)

    if save_clicked:
        save_edit(todo_id)
        if st.session_state.get("edit_error"):
            st.warning(st.session_state["edit_error"])
        else:
            st.rerun()

    if cancel_clicked:
        close_edit()
        st.rerun()


@st.dialog("할 일 삭제")
def delete_dialog(todo):
    todo_id = todo["id"]
    st.write("이 할 일을 삭제할까요?")
    st.text(todo["title"])
    with st.form(f"delete_form_{todo_id}"):
        delete_col, cancel_col = st.columns(2)
        with delete_col:
            delete_clicked = st.form_submit_button(
                "삭제", type="primary", use_container_width=True
            )
        with cancel_col:
            cancel_clicked = st.form_submit_button("취소", use_container_width=True)

    if delete_clicked:
        confirm_delete(todo_id)
        st.rerun()

    if cancel_clicked:
        close_delete()
        st.rerun()


def render_calendar(month, selected, counts):
    weekdays = st.columns(7)
    for column, weekday in zip(weekdays, CALENDAR_WEEKDAYS):
        column.markdown(f"<div class='weekday'>{weekday}</div>", unsafe_allow_html=True)

    month_rows = calendar.Calendar(firstweekday=calendar.SUNDAY).monthdayscalendar(
        month.year, month.month
    )
    today = date.today()
    for week in month_rows:
        columns = st.columns(7)
        for column, day in zip(columns, week):
            with column:
                if day == 0:
                    st.markdown("<div class='calendar-empty'></div>", unsafe_allow_html=True)
                    continue

                cell_date = date(month.year, month.month, day)
                is_today = cell_date == today
                is_selected = cell_date == selected
                st.button(
                    str(day),
                    key=f"calendar_{cell_date.isoformat()}",
                    type="primary" if is_selected else "secondary",
                    use_container_width=True,
                    on_click=select_date,
                    args=(cell_date,),
                )
                if is_today:
                    st.markdown("<div class='calendar-note'>오늘</div>", unsafe_allow_html=True)
                else:
                    st.markdown("<div class='calendar-note'>&nbsp;</div>", unsafe_allow_html=True)
                count = counts.get(cell_date.isoformat(), 0)
                count_label = f"{count}개" if count else "&nbsp;"
                st.markdown(
                    f"<div class='calendar-count'>{count_label}</div>",
                    unsafe_allow_html=True,
                )


def render_todo(todo):
    todo_id = todo["id"]
    checkbox_col, title_col, edit_col, delete_col = st.columns([0.55, 5.5, 1, 1])
    with checkbox_col:
        st.checkbox(
            "완료",
            value=bool(todo["completed"]),
            key=f"todo_done_{todo_id}",
            label_visibility="collapsed",
            on_change=toggle_todo,
            args=(todo_id,),
        )

    with title_col:
        escaped_title = html.escape(todo["title"])
        if todo["completed"]:
            st.markdown(
                f"<div class='todo-title completed'>{escaped_title}</div>",
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                f"<div class='todo-title'>{escaped_title}</div>",
                unsafe_allow_html=True,
            )

    with edit_col:
        st.button(
            "수정",
            key=f"edit_{todo_id}",
            use_container_width=True,
            on_click=open_edit,
            args=(todo_id, todo["title"], todo["due_date"]),
        )
    with delete_col:
        st.button(
            "삭제",
            key=f"delete_{todo_id}",
            use_container_width=True,
            on_click=open_delete,
            args=(todo_id,),
        )


initialize_database()

if "selected_date" not in st.session_state:
    st.session_state["selected_date"] = date.today()
if "calendar_month" not in st.session_state:
    st.session_state["calendar_month"] = st.session_state["selected_date"].replace(day=1)
if "add_title" not in st.session_state:
    st.session_state["add_title"] = ""
if "add_due_date" not in st.session_state:
    st.session_state["add_due_date"] = st.session_state["selected_date"]
if "view_filter" not in st.session_state:
    st.session_state["view_filter"] = "전체"

st.markdown(
    """
    <style>
    .block-container { max-width: 1500px; padding-top: 2rem; }
    .add-button-space { height: 1.7rem; }
    .calendar-empty { min-height: 5.5rem; }
    .weekday { text-align: center; font-weight: 700; padding: .35rem 0; }
    .calendar-note, .calendar-count { text-align: center; line-height: 1.35; }
    .calendar-note { min-height: 1.35rem; color: #a83243; font-size: .86rem; }
    .calendar-count { min-height: 1.35rem; font-size: .9rem; }
    .todo-title { white-space: normal; overflow-wrap: anywhere; padding: .35rem 0; }
    .todo-title.completed { color: #777; text-decoration: line-through; }
    [data-testid="stCheckbox"] { padding-top: .3rem; }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("할 일")

with st.form("add_todo_form", clear_on_submit=False):
    title_col, date_col, button_col = st.columns([6, 2.2, 1.1])
    with title_col:
        st.text_input("할 일 제목", key="add_title", placeholder="예: 3일차 실습 자료 미리 읽기")
    with date_col:
        st.date_input("마감 날짜", key="add_due_date")
    with button_col:
        st.markdown("<div class='add-button-space'></div>", unsafe_allow_html=True)
        st.form_submit_button("추가", type="primary", use_container_width=True, on_click=add_todo)

if st.session_state.get("add_error"):
    st.warning(st.session_state["add_error"])

notice = st.session_state.pop("notice", None)
if notice:
    level, message = notice
    getattr(st, level)(message)

selected_date = st.session_state["selected_date"]
calendar_month = st.session_state["calendar_month"]
month_counts = {}
for todo in fetch_todos():
    month_counts[todo["due_date"]] = month_counts.get(todo["due_date"], 0) + 1

left, right = st.columns([1.15, 0.95], gap="large")
with left:
    previous_col, month_col, next_col, today_col = st.columns([1.15, 1.4, 1.15, 0.8])
    with previous_col:
        st.button("‹ 이전 달", use_container_width=True, on_click=shift_month, args=(-1,))
    with month_col:
        st.markdown(
            f"<h2 class='month-heading'>{calendar_month.year}년 {calendar_month.month}월</h2>",
            unsafe_allow_html=True,
        )
    with next_col:
        st.button("다음 달 ›", use_container_width=True, on_click=shift_month, args=(1,))
    with today_col:
        st.button("오늘", use_container_width=True, on_click=go_to_today)

    render_calendar(calendar_month, selected_date, month_counts)

with right:
    weekday = KOREAN_WEEKDAYS[selected_date.weekday()]
    st.subheader(f"{selected_date.month}월 {selected_date.day}일({weekday}) 할 일")

    todos = fetch_todos(selected_date)
    completed_count = sum(bool(todo["completed"]) for todo in todos)
    st.write(f"완료 {completed_count}개 / 전체 {len(todos)}개")
    st.radio("보기", ("전체", "진행 중", "완료"), horizontal=True, key="view_filter")

    if not todos:
        st.info("이 날짜에는 할 일이 없습니다.")
    else:
        if st.session_state["view_filter"] == "진행 중":
            visible_todos = [todo for todo in todos if not todo["completed"]]
            empty_message = "진행 중인 할 일이 없습니다."
        elif st.session_state["view_filter"] == "완료":
            visible_todos = [todo for todo in todos if todo["completed"]]
            empty_message = "완료한 할 일이 없습니다."
        else:
            visible_todos = todos
            empty_message = ""

        if not visible_todos:
            st.info(empty_message)
        else:
            for todo in visible_todos:
                render_todo(todo)

if st.session_state.get("edit_id") is not None:
    edit_todo = next(
        (todo for todo in fetch_todos() if todo["id"] == st.session_state["edit_id"]),
        None,
    )
    if edit_todo:
        edit_dialog(edit_todo)

if st.session_state.get("delete_id") is not None:
    delete_todo = next(
        (todo for todo in fetch_todos() if todo["id"] == st.session_state["delete_id"]),
        None,
    )
    if delete_todo:
        delete_dialog(delete_todo)
