#!/usr/bin/env python3
"""Command Line Interface (CLI) entrypoint for the MFA Awareness Simulator."""

import argparse
import ctypes
import os
import sys
from typing import Callable, List, Optional, Sequence

from scenarios import Scenario, ScenarioOption, get_scenarios
from scoring import (
    CATEGORY_AMAN,
    CATEGORY_RENTAN,
    CATEGORY_WASPADA,
    DEFAULT_MAX_SCORE,
    DEFAULT_SCENARIO_COUNT,
    MAX_SCORE_PER_SCENARIO,
    AnswerDetail,
    EvaluationResult,
    categorize_single_score,
    categorize_total_score,
    evaluate_session,
    get_score_status_label,
)
from storage import StorageManager

APP_TITLE = "MFA AWARENESS SIMULATOR"
APP_VERSION = "2.0.0"
DIVIDER = "=" * 78
SUB_DIVIDER = "-" * 78


def _configure_utf8_streams() -> None:
    """Ensure stdout/stderr handle UTF-8 cleanly across Windows and Ubuntu Linux."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _enable_windows_ansi() -> bool:
    """Enable ANSI escape processing on Windows consoles when available."""
    if os.name != "nt":
        return True
    try:
        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        enable_vt = 0x0004
        for std_handle_id in (-11, -12):
            handle = kernel32.GetStdHandle(std_handle_id)
            if handle in (0, -1):
                continue
            mode = ctypes.c_ulong()
            if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
                kernel32.SetConsoleMode(handle, mode.value | enable_vt)
        return True
    except Exception:
        return False


class AnsiStyler:
    """Handles consistent ANSI color formatting with clean --no-color support."""

    RESET = "\033[0m"
    BOLD = "\033[1m"
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    RED = "\033[91m"
    CYAN = "\033[96m"

    def __init__(self, enabled: bool = True) -> None:
        self.enabled = enabled
        if self.enabled:
            _enable_windows_ansi()

    def wrap(self, text: str, *codes: str) -> str:
        """Apply ANSI escape codes if coloring is enabled."""
        if not self.enabled or not codes:
            return text
        return f"{''.join(codes)}{text}{self.RESET}"

    def category_code(self, category: str) -> str:
        """Return the ANSI color sequence mapped to AMAN, WASPADA, or RENTAN."""
        if category == CATEGORY_AMAN:
            return self.GREEN
        if category == CATEGORY_WASPADA:
            return self.YELLOW
        return self.RED

    def by_category(self, text: str, category: str, bold: bool = False) -> str:
        """Colorize text according to AMAN (Green), WASPADA (Yellow), or RENTAN (Red)."""
        color = self.category_code(category)
        if bold:
            return self.wrap(text, self.BOLD, color)
        return self.wrap(text, color)

    def header(self, text: str) -> str:
        """Highlight section headers consistently when color is active."""
        return self.wrap(text, self.BOLD, self.CYAN)


class MFASimulatorCLI:
    """Interactive CLI controller coordinating scenarios, scoring, and storage."""

    def __init__(
        self,
        storage: Optional[StorageManager] = None,
        input_fn: Callable[[str], str] = input,
        output_fn: Callable[[str], None] = print,
        use_color: bool = True,
    ) -> None:
        self.storage = storage or StorageManager()
        self.input_fn = input_fn
        self.output_fn = output_fn
        self.styler = AnsiStyler(enabled=use_color)
        self.scenarios: List[Scenario] = get_scenarios()

    def _emit(self, text: str = "") -> None:
        self.output_fn(text)

    def _emit_colored_block(
        self, label: str, body: str, category: str, indent: str = ""
    ) -> None:
        """Emit a labeled multi-line block with aligned continuation lines."""
        lines = body.splitlines() or [""]
        self._emit(f"{label}{self.styler.by_category(lines[0], category)}")
        pad = indent or (" " * len(label))
        for line in lines[1:]:
            self._emit(f"{pad}{self.styler.by_category(line.strip(), category)}")

    def _prompt_non_empty(self, prompt: str) -> str:
        while True:
            value = self.input_fn(prompt).strip()
            if value:
                return value
            self._emit(self.styler.by_category("[!] Input tidak boleh kosong. Silakan coba lagi.", CATEGORY_RENTAN))

    def _prompt_scenario_choice(self, scenario: Scenario) -> ScenarioOption:
        valid_keys = "/".join(opt.key for opt in scenario.options)
        while True:
            raw_choice = self.input_fn(f"Pilihan kamu ({valid_keys}): ").strip().upper()
            option = scenario.get_option(raw_choice)
            if option is not None:
                return option
            self._emit(
                self.styler.by_category(
                    f"[!] Pilihan tidak valid. Masukkan salah satu dari: {valid_keys}.",
                    CATEGORY_RENTAN,
                )
            )

    def show_banner(self) -> None:
        color_mode = "Aktif (ANSI)" if self.styler.enabled else "Nonaktif (--no-color)"
        self._emit(DIVIDER)
        self._emit(self.styler.header(f"  {APP_TITLE} v{APP_VERSION}"))
        self._emit("  Simulasi Edukasi Keamanan Multi-Factor Authentication (10 Skenario CLI)")
        self._emit(f"  Sistem Operasi : {self.storage.platform_label()} | Warna Terminal: {color_mode}")
        self._emit(DIVIDER)

    def show_menu(self) -> None:
        self._emit()
        self._emit(self.styler.header("MENU UTAMA:"))
        self._emit(f"  [1] Mulai Simulasi MFA ({len(self.scenarios)} Soal)")
        self._emit("  [2] Lihat Riwayat Simulasi (data/history.csv)")
        self._emit("  [3] Lihat Activity Log (data/activity.log)")
        self._emit("  [4] Cek & Terapkan Permission File (chmod)")
        self._emit("  [5] Panduan Scoring & Kategori Kesadaran")
        self._emit("  [0] Keluar")
        self._emit(SUB_DIVIDER)

    def run_simulation(self) -> EvaluationResult:
        """Execute all 10 educational MFA scenarios with live score and personal advice."""
        total_questions = len(self.scenarios)
        max_possible = total_questions * MAX_SCORE_PER_SCENARIO

        self._emit()
        self._emit(DIVIDER)
        self._emit(self.styler.header(f"  SESI SIMULASI EDUKASI MFA ({total_questions} SOAL)"))
        self._emit(DIVIDER)

        participant = self._prompt_non_empty("Masukkan Nama / NIM Peserta: ")
        self.storage.log_activity(
            f"Memulai simulasi {total_questions} soal untuk peserta '{participant}'."
        )

        scores: List[int] = []
        answer_details: List[AnswerDetail] = []
        running_total = 0

        for index, scenario in enumerate(self.scenarios, start=1):
            self._emit()
            self._emit(SUB_DIVIDER)
            self._emit(self.styler.header(f"[SOAL {index}/{total_questions}] {scenario.title}"))
            self._emit(f"Vektor Serangan : {scenario.attack_vector}")
            self._emit(SUB_DIVIDER)
            self._emit(scenario.situation)
            self._emit()
            self._emit(f"Pertanyaan: {scenario.question}")
            self._emit("Pilihan:")
            for option in scenario.options:
                self._emit(f"  {option.key}. {option.text}")
            self._emit()

            chosen = self._prompt_scenario_choice(scenario)
            scores.append(chosen.score)
            running_total += chosen.score

            single_cat = categorize_single_score(chosen.score)
            status_label = get_score_status_label(chosen.score)
            running_cat = categorize_total_score(
                running_total, max_score=index * MAX_SCORE_PER_SCENARIO
            )

            answer_details.append(
                AnswerDetail(
                    scenario_id=scenario.id,
                    scenario_title=scenario.title,
                    chosen_key=chosen.key,
                    score=chosen.score,
                    category=single_cat,
                    status_label=status_label,
                    feedback=chosen.feedback,
                    recommendation=chosen.recommendation,
                )
            )

            self._emit()
            self._emit(self.styler.header("[HASIL JAWABAN]"))
            self._emit(
                "Status               : "
                + self.styler.by_category(f"{status_label} ({single_cat})", single_cat, bold=True)
            )
            self._emit(
                "Skor soal ini        : "
                + self.styler.by_category(f"+{chosen.score}", single_cat, bold=True)
            )
            self._emit(
                "Total skor sementara : "
                + self.styler.by_category(
                    f"{running_total}/{max_possible} (progres {index}/{total_questions})",
                    running_cat,
                    bold=True,
                )
            )
            self._emit()
            self._emit_colored_block("Penjelasan           : ", chosen.feedback, single_cat)
            self._emit_colored_block("Rekomendasi Mitigasi : ", chosen.recommendation, single_cat)

            self.storage.log_activity(
                f"Peserta '{participant}' menjawab Soal {index}/{total_questions} "
                f"({scenario.title}) dengan opsi {chosen.key} "
                f"(skor={chosen.score}, total_sementara={running_total}/{max_possible}, status={single_cat})."
            )

        result = evaluate_session(participant, scores, answer_details=answer_details)
        self.storage.save_history(result)
        self.storage.log_activity(
            f"Simulasi selesai untuk '{result.participant_name}': "
            f"skor={result.total_score}/{result.max_score} ({result.percentage:.1f}%), "
            f"kategori={result.category}. Riwayat disimpan ke history.csv."
        )

        self._show_evaluation_summary(result)
        return result

    def _show_evaluation_summary(self, result: EvaluationResult) -> None:
        self._emit()
        self._emit(DIVIDER)
        self._emit(self.styler.header("  HASIL AKHIR SIMULASI MFA"))
        self._emit(DIVIDER)
        self._emit(f"  Nama Peserta   : {result.participant_name}")
        self._emit(
            "  Rincian Skor   : "
            + ", ".join(
                f"S{idx}={score}" for idx, score in enumerate(result.scenario_scores, start=1)
            )
        )
        self._emit(
            "  Total Skor     : "
            + self.styler.by_category(
                f"{result.total_score} / {result.max_score} ({result.percentage:.1f}%)",
                result.category,
                bold=True,
            )
        )
        self._emit(
            "  Kategori       : "
            + self.styler.by_category(result.category, result.category, bold=True)
        )
        self._emit(SUB_DIVIDER)
        self._emit(
            "  Ringkasan      : "
            + self.styler.by_category(result.recommendation, result.category)
        )

        if result.personalized_advice:
            self._emit(SUB_DIVIDER)
            self._emit(self.styler.header("  REKOMENDASI PERSONAL BERDASARKAN JAWABAN ANDA:"))
            for idx, advice in enumerate(result.personalized_advice, start=1):
                if advice.scenario_id > 0:
                    label = (
                        f"  {idx}. [{advice.priority}] Soal {advice.scenario_id}: "
                        f"{advice.scenario_title} (Pilihan {advice.chosen_key}, Skor {advice.score})"
                    )
                else:
                    label = f"  {idx}. [{advice.priority}] {advice.scenario_title}"
                self._emit(self.styler.by_category(label, advice.category, bold=True))
                self._emit_colored_block(
                    "     -> ", advice.recommendation, advice.category, indent="        "
                )

        self._emit(DIVIDER)

    def show_history(self) -> None:
        """Display saved simulation history from data/history.csv."""
        rows = self.storage.load_history()
        self.storage.log_activity(f"Melihat riwayat simulasi ({len(rows)} entri).")

        self._emit()
        self._emit(DIVIDER)
        self._emit(self.styler.header(f"  RIWAYAT SIMULASI ({self.storage.history_file})"))
        self._emit(DIVIDER)

        if not rows:
            self._emit("  Belum ada riwayat simulasi tersimpan.")
            self._emit(DIVIDER)
            return

        header = (
            f"  {'Waktu':<19} | {'Peserta':<18} | {'Total':>7} | {'Persen':>6} | {'Kategori':<8}"
        )
        self._emit(header)
        self._emit("  " + "-" * (len(header) - 2))
        for row in rows:
            name = row.get("participant_name", "")[:18]
            total_str = f"{row.get('total_score', '0'):>3}/{row.get('max_score', str(DEFAULT_MAX_SCORE)):<3}"
            pct_str = f"{row.get('percentage', '0.0'):>5}%"
            category = row.get("category", "")
            colored_cat = self.styler.by_category(f"{category:<8}", category, bold=True)
            self._emit(
                f"  {row.get('timestamp', ''):<19} | {name:<18} | "
                f"{total_str} | {pct_str} | {colored_cat}"
            )
        self._emit(DIVIDER)

    def show_activity_log(self, limit: int = 20) -> None:
        """Display recent entries from data/activity.log."""
        self.storage.log_activity("Membuka tampilan activity.log.")
        entries = self.storage.read_activity_log(limit=limit)

        self._emit()
        self._emit(DIVIDER)
        self._emit(
            self.styler.header(
                f"  ACTIVITY LOG TERBARU (maks {limit} baris) - {self.storage.activity_log_file}"
            )
        )
        self._emit(DIVIDER)
        if not entries:
            self._emit("  Activity log masih kosong.")
        else:
            for line in entries:
                self._emit(f"  {line}")
        self._emit(DIVIDER)

    def manage_permissions(self, apply_changes: bool = True) -> None:
        """Inspect and optionally apply chmod permissions on project files."""
        statuses = (
            self.storage.apply_chmod_permissions()
            if apply_changes
            else self.storage.get_permission_report()
        )
        action_label = "Menerapkan" if apply_changes else "Memeriksa"
        self.storage.log_activity(
            f"{action_label} permission file menggunakan chmod pada {self.storage.platform_label()}."
        )

        self._emit()
        self._emit(DIVIDER)
        self._emit(
            self.styler.header(
                f"  MANAJEMEN PERMISSION FILE (chmod) - {self.storage.platform_label()}"
            )
        )
        self._emit(DIVIDER)
        for status in statuses:
            try:
                rel_path = status.path.relative_to(self.storage.project_root)
            except ValueError:
                rel_path = status.path
            self._emit(
                f"  - {str(rel_path):<20} | target={status.target_mode:<6} | "
                f"aktif={status.actual_mode:<6}"
            )
            self._emit(f"    Info: {status.note}")
        self._emit(DIVIDER)

    def show_scoring_guide(self) -> None:
        """Display scoring rules (10, 5, 0) and AMAN / WASPADA / RENTAN thresholds."""
        self.storage.log_activity("Membuka panduan scoring dan kategori kesadaran.")
        self._emit()
        self._emit(DIVIDER)
        self._emit(self.styler.header("  PANDUAN SCORING & KATEGORI KESADARAN MFA"))
        self._emit(DIVIDER)
        self._emit("  Skor per Soal:")
        self._emit(
            "    - "
            + self.styler.by_category("Skor +10 (AMAN)   ", CATEGORY_AMAN, bold=True)
            + " : Respons paling aman & sesuai praktik terbaik keamanan MFA."
        )
        self._emit(
            "    - "
            + self.styler.by_category("Skor  +5 (WASPADA)", CATEGORY_WASPADA, bold=True)
            + " : Respons sebagian aman namun masih menyisakan celah risiko."
        )
        self._emit(
            "    - "
            + self.styler.by_category("Skor  +0 (RENTAN) ", CATEGORY_RENTAN, bold=True)
            + " : Respons berisiko tinggi / rentan terhadap eksploitasi."
        )
        self._emit()
        self._emit(
            f"  Kategori Total ({DEFAULT_SCENARIO_COUNT} Soal, Skor Maksimal = {DEFAULT_MAX_SCORE}):"
        )
        self._emit(
            "    - "
            + self.styler.by_category(f"{CATEGORY_AMAN:<8}", CATEGORY_AMAN, bold=True)
            + " (80 - 100 | >= 80.0%)   : Kesadaran MFA sangat baik (Hijau)."
        )
        self._emit(
            "    - "
            + self.styler.by_category(f"{CATEGORY_WASPADA:<8}", CATEGORY_WASPADA, bold=True)
            + " (50 -  79 | 50.0%-79.9%) : Perlu perbaikan kebiasaan (Kuning)."
        )
        self._emit(
            "    - "
            + self.styler.by_category(f"{CATEGORY_RENTAN:<8}", CATEGORY_RENTAN, bold=True)
            + " ( 0 -  49 | < 50.0%)    : Risiko tinggi terkena bypass MFA (Merah)."
        )
        self._emit(DIVIDER)

    def run_interactive(self) -> int:
        """Run the main interactive CLI loop."""
        self.storage.ensure_storage()
        self.storage.apply_chmod_permissions()
        self.storage.log_activity("Aplikasi MFA Awareness Simulator dimulai (mode interaktif).")
        self.show_banner()

        while True:
            self.show_menu()
            try:
                choice = self.input_fn("Pilih menu (0-5): ").strip()
            except (KeyboardInterrupt, EOFError):
                self._emit("\n[!] Sesi dihentikan oleh pengguna.")
                self.storage.log_activity("Aplikasi dihentikan melalui interrupt/EOF.", level="WARN")
                return 0

            if choice == "1":
                try:
                    self.run_simulation()
                except (KeyboardInterrupt, EOFError):
                    self._emit("\n[!] Simulasi dibatalkan sebelum selesai.")
                    self.storage.log_activity("Simulasi dibatalkan oleh pengguna.", level="WARN")
            elif choice == "2":
                self.show_history()
            elif choice == "3":
                self.show_activity_log()
            elif choice == "4":
                self.manage_permissions(apply_changes=True)
            elif choice == "5":
                self.show_scoring_guide()
            elif choice == "0":
                self._emit("\nTerima kasih telah menggunakan MFA Awareness Simulator. Tetap waspada!")
                self.storage.log_activity("Aplikasi ditutup secara normal oleh pengguna.")
                return 0
            else:
                self._emit(
                    self.styler.by_category(
                        "[!] Pilihan menu tidak valid. Silakan masukkan angka 0 sampai 5.",
                        CATEGORY_RENTAN,
                    )
                )


def build_arg_parser() -> argparse.ArgumentParser:
    """Build CLI argument parser for interactive and non-interactive inspection flags."""
    parser = argparse.ArgumentParser(
        prog="mfa-awareness-simulator",
        description="MFA Awareness Simulator CLI - Edukasi Keamanan Multi-Factor Authentication",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="Nonaktifkan warna ANSI pada output terminal.",
    )
    parser.add_argument(
        "--chmod",
        action="store_true",
        help="Terapkan permission chmod pada file project dan tampilkan laporan lalu keluar.",
    )
    parser.add_argument(
        "--history",
        action="store_true",
        help="Tampilkan riwayat simulasi dari data/history.csv lalu keluar.",
    )
    parser.add_argument(
        "--log",
        action="store_true",
        help="Tampilkan activity log terbaru dari data/activity.log lalu keluar.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {APP_VERSION}",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Application entrypoint compatible with Windows and Ubuntu Linux."""
    _configure_utf8_streams()
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    env_no_color = bool(os.environ.get("NO_COLOR", "").strip())
    use_color = not (args.no_color or env_no_color)

    storage = StorageManager()
    cli = MFASimulatorCLI(storage=storage, use_color=use_color)

    if args.chmod:
        cli.manage_permissions(apply_changes=True)
        return 0
    if args.history:
        cli.show_history()
        return 0
    if args.log:
        cli.show_activity_log()
        return 0

    return cli.run_interactive()


if __name__ == "__main__":
    raise SystemExit(main())
