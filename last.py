import math
import random
import heapq
import os
import platform
import subprocess
import pandas as pd
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.chart import LineChart, Reference

# GUI 모드 선택을 위한 tkinter 임포트
import tkinter as tk
from tkinter import messagebox

# --- 1. GUI 시작 모드 선택창 구현 ---
def ask_simulation_mode():
    root = tk.Tk()
    root.title("시뮬레이션 모드 선택")
    root.geometry("380x160")
    root.resizable(False, False)
    
    # 윈도우 중앙 정렬
    screen_width = root.winfo_screenwidth()
    screen_height = root.winfo_screenheight()
    x = (screen_width // 2) - (380 // 2)
    y = (screen_height // 2) - (160 // 2)
    root.geometry(f"380x160+{x}+{y}")

    selected_mode = {"mode": "headless"} # 기본값

    label = tk.Label(root, text="시뮬레이션 실행 모드를 선택하세요", font=("Malgun Gothic", 12, "bold"))
    label.pack(pady=15)

    def select_visual():
        selected_mode["mode"] = "visual"
        root.destroy()

    def select_headless():
        selected_mode["mode"] = "headless"
        root.destroy()

    btn_vis = tk.Button(root, text="실시간 시각화 모드 (Pygame 화면 표시)", command=select_visual, width=32, bg="#D9E1F2", font=("Malgun Gothic", 10))
    btn_vis.pack(pady=5)

    btn_hed = tk.Button(root, text="고속 백그라운드 모드 (콘솔 진행도만 표시)", command=select_headless, width=32, bg="#F2F4F7", font=("Malgun Gothic", 10))
    btn_hed.pack(pady=5)

    root.mainloop()
    return selected_mode["mode"]

# 모드 선택 실행
SIM_MODE = ask_simulation_mode()

# --- 2. 시뮬레이션 환경 설정 상수 (규모 및 복잡도 축소) ---
NUM_RUNS = 100
COLS, ROWS = 20, 20       # 맵 규모 축소 (기존 25x25 -> 20x20)
GRID_SIZE = 25            # 격자 가시성 확보를 위해 크기 소폭 상향
WIDTH = COLS * GRID_SIZE
HEIGHT = ROWS * GRID_SIZE + 50
START_X, START_Y = COLS // 2, ROWS // 2
MAX_STEPS = 5000          # 제한 시간 타이머 설정

if SIM_MODE == "visual":
    import pygame
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption("SLAM 실시간 시뮬레이션 진행 중...")
    clock = pygame.time.Clock()
    font = pygame.font.SysFont("malgungothic", 14)

# --- 3. 가상 에이전트 클래스 ---
class SimAgent:
    def __init__(self, x, y):
        self.x = x
        self.y = y
        self.angle = 0.0
        self.speed = 4.5
        self.turn_speed = 0.18
        self.fov = math.radians(120)
        self.num_rays = 24
        self.max_ray_len = 130

    def step(self, true_map, known_map):
        d_front = self.get_ray_dist(self.angle, true_map)
        d_left = self.get_ray_dist(self.angle - math.radians(35), true_map)
        d_right = self.get_ray_dist(self.angle + math.radians(35), true_map)

        if d_front < 35 or d_left < 25 or d_right < 25:
            if d_left > d_right:
                self.angle -= self.turn_speed
            else:
                self.angle += self.turn_speed
        else:
            self.angle += random.uniform(-0.12, 0.12)

        new_x = self.x + math.cos(self.angle) * self.speed
        new_y = self.y + math.sin(self.angle) * self.speed

        gx, gy = int(new_x // GRID_SIZE), int(new_y // GRID_SIZE)
        if 0 <= gx < COLS and 0 <= gy < ROWS and true_map[gy][gx] == 0:
            self.x = new_x
            self.y = new_y
        else:
            self.angle += random.uniform(1.0, 2.0)

        # 레이캐스팅 매핑 업데이트
        start_angle = self.angle - self.fov / 2
        step_angle = self.fov / self.num_rays
        for i in range(self.num_rays):
            r_angle = start_angle + i * step_angle
            for depth in range(0, self.max_ray_len, 4):
                rx = self.x + math.cos(r_angle) * depth
                ry = self.y + math.sin(r_angle) * depth
                fgx, fgy = int(rx // GRID_SIZE), int(ry // GRID_SIZE)
                if 0 <= fgx < COLS and 0 <= fgy < ROWS:
                    if true_map[fgy][fgx] == 1:
                        known_map[fgy][fgx] = 1
                        break
                    else:
                        known_map[fgy][fgx] = 0
                else:
                    break

    def get_ray_dist(self, angle, true_map):
        for depth in range(0, self.max_ray_len, 3):
            rx = self.x + math.cos(angle) * depth
            ry = self.y + math.sin(angle) * depth
            gx, gy = int(rx // GRID_SIZE), int(ry // GRID_SIZE)
            if 0 <= gx < COLS and 0 <= gy < ROWS:
                if true_map[gy][gx] == 1:
                    return depth
            else:
                return depth
        return self.max_ray_len

# --- 4. 복잡도가 축소된 맵 생성 및 유효성 검사 함수 ---
def generate_optimized_map():
    while True:
        grid = [[0 for _ in range(COLS)] for _ in range(ROWS)]
        for y in range(ROWS):
            for x in range(COLS):
                if x == 0 or y == 0 or x == COLS - 1 or y == ROWS - 1:
                    grid[y][x] = 1
                elif random.random() < 0.16:  # 복잡도 완화 (기존 0.22 -> 0.16)
                    grid[y][x] = 1
        grid[START_Y][START_X] = 0

        # Flood-Fill (BFS) 공간 검사
        visited = set()
        queue = [(START_X, START_Y)]
        visited.add((START_X, START_Y))
        while queue:
            cx, cy = queue.pop(0)
            for dx, dy in [(-1,0), (1,0), (0,-1), (0,1)]:
                nx, ny = cx + dx, cy + dy
                if 0 <= nx < COLS and 0 <= ny < ROWS:
                    if grid[ny][nx] == 0 and (nx, ny) not in visited:
                        visited.add((nx, ny))
                        queue.append((nx, ny))

        # 최소 주행 격자 보장 (20x20 스케일에 맞춰 제한 하향 조정)
        if len(visited) >= 120:
            break

    # 고립 지역 메우기
    for y in range(ROWS):
        for x in range(COLS):
            if grid[y][x] == 0 and (x, y) not in visited:
                grid[y][x] = 1

    # 가시적 대상 타일셋 도출
    observable = set(visited)
    for (vx, vy) in visited:
        for dx in [-1, 0, 1]:
            for dy in [-1, 0, 1]:
                nx, ny = vx + dx, vy + dy
                if 0 <= nx < COLS and 0 <= ny < ROWS and grid[ny][nx] == 1:
                    observable.add((nx, ny))

    return grid, observable, len(visited)

# --- 5. 시뮬레이션 메인 반복 실행부 ---
print(f"선택된 모드: [{SIM_MODE.upper()}] - 100회 시뮬레이션을 시작합니다.")
results = []
random.seed(42)

for run_id in range(1, NUM_RUNS + 1):
    true_map, observable_tiles, num_empty = generate_optimized_map()
    known_map = [[-1 for _ in range(COLS)] for _ in range(ROWS)]
    
    agent = SimAgent(START_X * GRID_SIZE + GRID_SIZE//2, START_Y * GRID_SIZE + GRID_SIZE//2)
    steps = 0
    success = False
    
    # 각 회차별 내부 루프
    while steps < MAX_STEPS:
        if SIM_MODE == "visual":
            # Pygame 이벤트 처리 (창 닫기용)
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    print("사용자에 의해 시뮬레이션이 종료되었습니다.")
                    exit()

        agent.step(true_map, known_map)
        steps += 1
        
        # 탐사 완료율 검사
        explored_count = sum(1 for (ox, oy) in observable_tiles if known_map[oy][ox] != -1)
        coverage = explored_count / len(observable_tiles)
        
        if coverage >= 1.0:
            success = True
            break

        # 실시간 시각화 렌더링 파트
        if SIM_MODE == "visual" and steps % 2 == 0:  # 드로우 부하 감소를 위해 2스텝당 1회 드로우
            screen.fill((20, 20, 20))
            for y in range(ROWS):
                for x in range(COLS):
                    rect = pygame.Rect(x * GRID_SIZE, y * GRID_SIZE, GRID_SIZE, GRID_SIZE)
                    if known_map[y][x] == -1:
                        pygame.draw.rect(screen, (30, 30, 30), rect)
                    elif known_map[y][x] == 1:
                        pygame.draw.rect(screen, (80, 80, 80), rect)
                    elif known_map[y][x] == 0:
                        pygame.draw.rect(screen, (240, 240, 240), rect)
            
            # 에이전트 위치 표시
            pygame.draw.circle(screen, (0, 0, 255), (int(agent.x), int(agent.y)), 6)
            
            # 하단 상태 바 정보 텍스트
            pygame.draw.rect(screen, (40, 40, 45), (0, HEIGHT-50, WIDTH, 50))
            info_text = f"Run: {run_id}/100  |  탐사율: {coverage*100:.1f}%  |  Steps: {steps}"
            img_text = font.render(info_text, True, (255, 255, 255))
            screen.blit(img_text, (15, HEIGHT - 32))
            
            pygame.display.flip()
            clock.tick(500)  # 시각화 상태에서도 매우 빠르게 동작하도록 FPS 한도 상향

    time_sec = steps / 60.0
    results.append({
        "Run ID": run_id,
        "Total Tiles": COLS * ROWS,
        "Walkable Tiles": num_empty,
        "Observable Tiles": len(observable_tiles),
        "Steps Taken": steps,
        "Time (Sec)": round(time_sec, 2),
        "Success": "Success" if success else "Timeout"
    })
    
    print(f"시뮬레이션 회차 완료: {run_id:3d} / 100 | 소요 시간: {time_sec:5.2f}초 | 결과: {results[-1]['Success']}")

if SIM_MODE == "visual":
    pygame.quit()

df = pd.DataFrame(results)

# --- 6. 정밀 스타일링 기반 엑셀 디자인 & 요청 요약문 삽입 ---
wb = openpyxl.Workbook()

NAVY_HEADER = "1F4E78"
ICE_BLUE = "D9E1F2"
ZEBRA_LIGHT = "F2F4F7"
BORDER_GRAY = "D9D9D9"

font_title = Font(name="Malgun Gothic", size=15, bold=True, color="1F4E78")
font_header = Font(name="Malgun Gothic", size=11, bold=True, color="FFFFFF")
font_bold = Font(name="Malgun Gothic", size=11, bold=True)
font_regular = Font(name="Malgun Gothic", size=10)

fill_navy = PatternFill(start_color=NAVY_HEADER, end_color=NAVY_HEADER, fill_type="solid")
fill_ice = PatternFill(start_color=ICE_BLUE, end_color=ICE_BLUE, fill_type="solid")
fill_zebra = PatternFill(start_color=ZEBRA_LIGHT, end_color=ZEBRA_LIGHT, fill_type="solid")
thin_side = Side(border_style="thin", color=BORDER_GRAY)
border_all = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

# 요약 보고서 시트 작성
ws_sum = wb.active
ws_sum.title = "요약 보고서 (Summary)"
ws_sum.views.sheetView[0].showGridLines = True

ws_sum.merge_cells("A1:I1")
ws_sum["A1"] = "스케일 최적화 자율 탐사 시뮬레이션 분석 보고서"
ws_sum["A1"].font = font_title
ws_sum["A1"].alignment = Alignment(horizontal="center", vertical="center")
ws_sum.row_dimensions[1].height = 40

# KPI 보드 빌드
kpi_setup = [
    ("A", "총 테스트 횟수", 100, "#,##0 \"회\""),
    ("C", "평균 탐사 시간", "=AVERAGE('시뮬레이션 데이터 (Data)'!F2:F101)", "0.00 \"초\""),
    ("E", "최단 탐사 시간", "=MIN('시뮬레이션 데이터 (Data)'!F2:F101)", "0.00 \"초\""),
    ("G", "탐사 성공률", '=COUNTIF(\'시뮬레이션 데이터 (Data)\'!G2:G101, "Success")/100', "0.0%")
]

for col, title, val, num_fmt in kpi_setup:
    ws_sum[f"{col}3"] = title
    ws_sum[f"{col}3"].font = Font(name="Malgun Gothic", size=10, color="595959", bold=True)
    ws_sum[f"{col}3"].fill = fill_ice
    ws_sum[f"{col}3"].alignment = Alignment(horizontal="center", vertical="center")
    
    ws_sum[f"{col}4"] = val
    ws_sum[f"{col}4"].font = Font(name="Malgun Gothic", size=14, bold=True, color="1F4E78")
    ws_sum[f"{col}4"].fill = fill_ice
    ws_sum[f"{col}4"].alignment = Alignment(horizontal="center", vertical="center")
    ws_sum[f"{col}4"].number_format = num_fmt

# 통계 지표 테이블
ws_sum["A6"] = "통계적 성능 분석 지표"
ws_sum["A6"].font = Font(name="Malgun Gothic", size=12, bold=True, color="1F4E78")

for c_idx, h in enumerate(["지표 (Metric)", "값 (Value)"], start=1):
    cell = ws_sum.cell(row=7, column=c_idx, value=h)
    cell.font = font_header
    cell.fill = fill_navy
    cell.alignment = Alignment(horizontal="center")

stats_rows = [
    ("평균 소요 Ticks", "=AVERAGE('시뮬레이션 데이터 (Data)'!E2:E101)", "#,##0"),
    ("평균 소요 시간", "=AVERAGE('시뮬레이션 데이터 (Data)'!F2:F101)", "0.00 \"초\""),
    ("최대 소요 시간", "=MAX('시뮬레이션 데이터 (Data)'!F2:F101)", "0.00 \"초\""),
    ("최단 소요 시간", "=MIN('시뮬레이션 데이터 (Data)'!F2:F101)", "0.00 \"초\""),
    ("시간 표준편차", "=STDEV('시뮬레이션 데이터 (Data)'!F2:F101)", "0.00")
]

for r_idx, (m, formula, fmt) in enumerate(stats_rows, start=8):
    c1 = ws_sum.cell(row=r_idx, column=1, value=m)
    c2 = ws_sum.cell(row=r_idx, column=2, value=formula)
    c1.font = font_regular
    c2.font = font_bold
    c1.border = border_all
    c2.border = border_all
    c2.number_format = fmt
    c2.alignment = Alignment(horizontal="right")

# ★ 사용자가 전달한 결과 요약문 반영 피드백 패널 ★
ws_sum["D6"] = "시뮬레이션 핵심 결과 요약"
ws_sum["D6"].font = Font(name="Malgun Gothic", size=12, bold=True, color="1F4E78")

conclusions = [
    "1. 고립 지형 차단 시스템 입증: 최소 주행 격자 보장 기능을 통해 초소형의 닫힌방에 생성되어 0.1초만에 모든 탐사를 종료하여 결과의 신뢰성을 줄이는 문제를 방지하였습니다.",
    "2. 편차 원인 분석: 아바타의 센서 범위와 기본 자율 장애물 회피 기동의 특성상 복잡한 막다른 골목이나 미로형 연쇄 벽 구역이 많이 포함될수록 탐사 완수 시간이 누적 및 지연되어 탐사를 완료하지 못하는 경향을 보임.",
    "3. 규모 및 복잡도 최적화 조치: 기존 맵 크기 및 구조가 불필요하게 비대하여 제한 시간 내 완수가 어렵던 경향을 반영하여, 본 버전에서는 맵의 규모(20x20)와 벽 조밀도(16%)를 균형 있게 축소함으로써 전체적인 기동 완성도와 성공률을 대폭 끌어올렸습니다."
]

for idx, text in enumerate(conclusions):
    r = 7 + idx
    ws_sum.merge_cells(start_row=r, start_column=4, end_row=r, end_column=9)
    cell = ws_sum.cell(row=r, column=4, value=text)
    cell.font = font_regular
    cell.alignment = Alignment(wrap_text=True, vertical="top")

# 로우 데이터 시트 구축
ws_data = wb.create_sheet(title="시뮬레이션 데이터 (Data)")
ws_data.views.sheetView[0].showGridLines = True

for c_idx, h in enumerate(list(df.columns), start=1):
    cell = ws_data.cell(row=1, column=c_idx, value=h)
    cell.font = font_header
    cell.fill = fill_navy
    cell.alignment = Alignment(horizontal="center")

for r_idx, row in df.iterrows():
    row_num = r_idx + 2
    use_zebra = (r_idx % 2 == 1)
    for c_idx, val in enumerate(row, start=1):
        cell = ws_data.cell(row=row_num, column=c_idx, value=val)
        cell.font = font_regular
        cell.border = border_all
        if use_zebra:
            cell.fill = fill_zebra
            
        if c_idx in [1, 2, 3, 4, 5]:
            cell.alignment = Alignment(horizontal="right")
            cell.number_format = "#,##0"
        elif c_idx == 6:
            cell.alignment = Alignment(horizontal="right")
            cell.number_format = "0.00"
        else:
            cell.alignment = Alignment(horizontal="center")
            if val == "Success":
                cell.font = Font(name="Malgun Gothic", size=10, color="2E6930", bold=True)

ws_data.auto_filter.ref = f"A1:G{len(df)+1}"

# 가독성을 위한 열 너비 자동 조절 알고리즘
for ws in [ws_sum, ws_data]:
    for col in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col[0].column)
        for cell in col:
            if cell.value:
                val_str = str(cell.value)
                visual_len = sum(2 if ord(char) > 128 else 1 for char in val_str)
                if visual_len > max_len:
                    max_len = visual_len
        ws.column_dimensions[col_letter].width = max(max_len + 3, 11)

ws_sum.column_dimensions['A'].width = 24
ws_sum.column_dimensions['B'].width = 14

# 차트 객체 디자인 바인딩
chart = LineChart()
chart.title = "회차별 전역 탐사 완료 소요 시간 변동 추이 (100 Runs)"
chart.style = 13
chart.y_axis.title = "소요 시간 (초)"
chart.x_axis.title = "시뮬레이션 회차 (Run ID)"

data_ref = Reference(ws_data, min_col=6, min_row=1, max_row=101)
cats_ref = Reference(ws_data, min_col=1, min_row=2, max_row=101)
chart.add_data(data_ref, titles_from_data=True)
chart.set_categories(cats_ref)
chart.legend = None
chart.width = 19
chart.height = 10
ws_sum.add_chart(chart, "A14")

# 파일 보존 저장
file_name = "Raycasting_SLAM_Simulation_Report.xlsx"
abs_path = os.path.abspath(file_name)
wb.save(file_name)
print(f"\n[성공] 엑셀 리포트 작성이 완료되어 다음 경로에 확실히 저장되었습니다:\n-> {abs_path}")

# --- 7. 파일이 위치한 폴더 자동 열기 로직 구현 ---
print("엑셀 파일이 저장된 폴더를 자동으로 엽니다...")
folder_path = os.path.dirname(abs_path)

current_os = platform.system()
if current_os == "Windows":
    os.startfile(folder_path)
elif current_os == "Darwin":  # macOS
    subprocess.Popen(["open", folder_path])
else:  # Linux 기반 환경
    subprocess.Popen(["xdg-open", folder_path])