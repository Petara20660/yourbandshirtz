from __future__ import annotations

import argparse
import importlib.util
import shutil
import sqlite3
import sys
from pathlib import Path
from typing import Sequence

from .config import Config, default_config_path, default_roots, write_initial_config
from .errors import ConfigurationError, OfflineAIError
from .image import DiffusersImageBackend
from .llm import LlamaCppBackend
from .organizer import CONFIRMATION, Organizer, format_action
from .paths import ensure_allowed, expand_path
from .rag import RAGIndexer, RAGStore
from .transcribe import WhisperCppBackend

CHAT_SYSTEM = "Olet paikallinen suomenkielinen avustaja. Vastaa selkeästi, tiiviisti ja rehellisesti."
CODE_SYSTEM = (
    "Olet paikallinen koodiavustaja. Anna täsmällisiä vastauksia, perustele virheet "
    "ja merkitse epävarmat oletukset. Älä väitä ajaneesi koodia, ellet ole ajanut sitä."
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="offline-ai", description="Paikallinen ja offline-tilassa toimiva AI-avustaja")
    parser.add_argument("--config", help="Config-tiedoston polku")
    commands = parser.add_subparsers(dest="command", required=True)

    init_parser = commands.add_parser("init", help="Luo paikallinen config-tiedosto")
    init_parser.add_argument("--root", action="append", default=[], help="Sallittu datajuuri; voidaan toistaa")

    chat_parser = commands.add_parser("chat", help="Tekstin tuottaminen, kääntäminen ja ideointi")
    _add_llm_arguments(chat_parser)

    code_parser = commands.add_parser("code", help="Koodin kirjoittaminen ja selittäminen")
    _add_llm_arguments(code_parser)

    rag_parser = commands.add_parser("rag", help="Paikallisten dokumenttien RAG-haku")
    rag_commands = rag_parser.add_subparsers(dest="rag_command", required=True)
    index_parser = rag_commands.add_parser("index", help="Indeksoi tekstitiedostot ja PDF-tiedostot")
    index_parser.add_argument("--source", required=True)
    index_parser.add_argument("--database", required=True)
    ask_parser = rag_commands.add_parser("ask", help="Vastaa kysymykseen indeksoitujen lähteiden perusteella")
    ask_parser.add_argument("--database", required=True)
    ask_parser.add_argument("--question", required=True)
    ask_parser.add_argument("--model")
    ask_parser.add_argument("--threads", type=int, default=4)
    ask_parser.add_argument("--top-k", type=int, default=4)

    transcribe_parser = commands.add_parser("transcribe", help="Litteroi äänitiedoston whisper.cpp-ohjelmalla")
    transcribe_parser.add_argument("--input", required=True)
    transcribe_parser.add_argument("--output", required=True)
    transcribe_parser.add_argument("--model")
    transcribe_parser.add_argument("--whisper-binary")
    transcribe_parser.add_argument("--ffmpeg-binary")
    transcribe_parser.add_argument("--language", default="fi")

    image_parser = commands.add_parser("image", help="Kokeellinen paikallinen kuvagenerointi CPU:lla")
    image_parser.add_argument("--prompt", required=True)
    image_parser.add_argument("--output", required=True)
    image_parser.add_argument("--model")
    image_parser.add_argument("--steps", type=int, default=1)
    image_parser.add_argument("--width", type=int, default=256)
    image_parser.add_argument("--height", type=int, default=256)
    image_parser.add_argument("--guidance-scale", type=float, default=0.0)

    organize_parser = commands.add_parser("organize", help="Suunnittele, toteuta ja palauta tiedostosiirtoja")
    organize_commands = organize_parser.add_subparsers(dest="organize_command", required=True)
    plan_parser = organize_commands.add_parser("plan", help="Laadi siirtosuunnitelma muuttamatta tiedostoja")
    plan_parser.add_argument("--source", required=True)
    plan_parser.add_argument("--destination", required=True)
    plan_parser.add_argument("--recursive", action="store_true")
    plan_parser.add_argument("--output", required=True)
    apply_parser = organize_commands.add_parser("apply", help="Näytä ja vahvista siirtosuunnitelma")
    apply_parser.add_argument("--plan", required=True)
    rollback_parser = organize_commands.add_parser("rollback", help="Palauta yksi vahvistettu operaatio")
    rollback_parser.add_argument("--operation-id", required=True)

    commands.add_parser("doctor", help="Tarkista paikallinen ympäristö ilman verkkokutsuja")
    return parser


def _add_llm_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--prompt", required=True)
    parser.add_argument("--model")
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--max-tokens", type=int, default=512)


def _required_model(value: str | None, configured: Path | None, name: str) -> Path:
    selected = value or configured
    if selected is None:
        raise ConfigurationError(f"{name} puuttuu. Anna --model tai aseta se config-tiedostoon.")
    return expand_path(selected)


def _print_plan(actions: Sequence[object]) -> None:
    if not actions:
        print("Ei siirrettäviä tiedostoja.")
        return
    for action in actions:
        print(format_action(action))


def _dispatch(args: argparse.Namespace, config: Config) -> int:
    if args.command in {"chat", "code"}:
        backend = LlamaCppBackend(
            _required_model(args.model, config.llm_model, "LLM-malli"),
            threads=args.threads,
        )
        system = CHAT_SYSTEM if args.command == "chat" else CODE_SYSTEM
        print(backend.generate(args.prompt, system=system, max_tokens=args.max_tokens))
        return 0

    if args.command == "rag" and args.rag_command == "index":
        summary = RAGIndexer(config).index(args.source, args.database)
        print(f"Indeksoitiin {summary.files_indexed} tiedostoa ja {summary.chunks_indexed} tekstipalaa.")
        for warning in summary.warnings:
            print(f"Varoitus: {warning}", file=sys.stderr)
        return 0

    if args.command == "rag" and args.rag_command == "ask":
        database = ensure_allowed(args.database, config, must_exist=True)
        backend = LlamaCppBackend(
            _required_model(args.model, config.llm_model, "LLM-malli"),
            threads=args.threads,
        )
        answer = RAGStore(database).ask(args.question, backend, limit=args.top_k)
        print(answer.text)
        if answer.sources:
            print("\nLähteet:")
            for index, source in enumerate(answer.sources, start=1):
                page = f", sivu {source.page}" if source.page is not None else ""
                print(f"[{index}] {source.source}{page}")
        return 0

    if args.command == "transcribe":
        source = ensure_allowed(args.input, config, must_exist=True)
        destination = ensure_allowed(args.output, config)
        whisper_binary = args.whisper_binary or config.whisper_binary
        if not whisper_binary:
            raise ConfigurationError("whisper_binary puuttuu. Anna --whisper-binary tai aseta se config-tiedostoon.")
        backend = WhisperCppBackend(
            _required_model(args.model, config.whisper_model, "Whisper-malli"),
            whisper_binary,
            ffmpeg_binary=args.ffmpeg_binary or config.ffmpeg_binary,
        )
        backend.transcribe(source, destination, language=args.language)
        print(f"Litterointi tallennettu: {destination}")
        return 0

    if args.command == "image":
        destination = ensure_allowed(args.output, config)
        backend = DiffusersImageBackend(_required_model(args.model, config.image_model, "Kuvamalli"))
        backend.generate(
            args.prompt,
            destination,
            steps=args.steps,
            width=args.width,
            height=args.height,
            guidance_scale=args.guidance_scale,
        )
        print(f"Kuva tallennettu: {destination}")
        return 0

    if args.command == "organize":
        organizer = Organizer(config)
        if args.organize_command == "plan":
            plan = organizer.plan(args.source, args.destination, recursive=args.recursive)
            output = ensure_allowed(args.output, config)
            plan.save(output)
            _print_plan(plan.actions)
            for warning in plan.warnings:
                print(f"Varoitus: {warning}", file=sys.stderr)
            print(f"Suunnitelma tallennettu: {output}")
            return 0
        if args.organize_command == "apply":
            plan_path = ensure_allowed(args.plan, config, must_exist=True)
            from .organizer import MovePlan

            plan = MovePlan.load(plan_path)
            _print_plan(plan.actions)
            if not plan.actions:
                return 0
            confirmation = input(f"Kirjoita {CONFIRMATION} toteuttaaksesi kaikki yllä näkyvät siirrot: ")
            records = organizer.apply(plan, confirmation=confirmation)
            print(f"Operaatio {records[0].operation_id} toteutettu. Lokitiedot: {config.log_path}")
            return 0
        if args.organize_command == "rollback":
            records = organizer.pending_rollback(args.operation_id)
            _print_plan([record.action for record in records])
            if not records:
                return 0
            confirmation = input(f"Kirjoita {CONFIRMATION} palauttaaksesi yllä näkyvät siirrot: ")
            organizer.rollback(records, confirmation=confirmation)
            print(f"Operaatio {args.operation_id} palautettu.")
            return 0

    if args.command == "doctor":
        return _doctor(config, args.config)

    raise ConfigurationError("Tuntematon komento.")


def _doctor(config: Config, config_argument: str | None) -> int:
    print(f"Config: {expand_path(config_argument) if config_argument else default_config_path()}")
    print("Sallitut juuret:")
    for root in config.allowed_roots:
        print(f"  {root}")
    if not config.allowed_roots:
        print("  PUUTTUU: aja offline-ai init")
    try:
        connection = sqlite3.connect(":memory:")
        connection.execute("CREATE VIRTUAL TABLE fts_check USING fts5(content)")
        connection.close()
        print("SQLite FTS5: OK")
    except sqlite3.OperationalError:
        print("SQLite FTS5: PUUTTUU")
    for module in ("llama_cpp", "pypdf", "torch", "diffusers"):
        status = "OK" if importlib.util.find_spec(module) else "ei asennettu (valinnainen)"
        print(f"Python-moduuli {module}: {status}")
    for name, binary in (("whisper-cli", config.whisper_binary), ("ffmpeg", config.ffmpeg_binary)):
        status = shutil.which(binary) if binary else None
        print(f"Ohjelma {name}: {status or 'ei löydy'}")
    for name, model in (
        ("LLM", config.llm_model),
        ("Whisper", config.whisper_model),
        ("Kuva", config.image_model),
    ):
        status = "OK" if model and model.exists() else "ei löydy"
        print(f"Malli {name}: {status}")
    print("Sovellus ei tee verkkokutsuja. Mallien lataaminen on erillinen asennusvaihe.")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "init":
            path = expand_path(args.config) if args.config else default_config_path()
            roots = tuple(expand_path(root) for root in args.root) if args.root else default_roots()
            write_initial_config(path, roots)
            print(f"Config luotu: {path}")
            return 0
        config = Config.load(args.config)
        return _dispatch(args, config)
    except OfflineAIError as error:
        print(f"Virhe: {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("Keskeytetty.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
