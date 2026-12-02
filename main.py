import argparse
import sys

from src.config import ConfigError
from src.services.automation_service import AutomationService


def main():
    parser = argparse.ArgumentParser(description="Automação Jira + IA + Qase")
    parser.add_argument("--story", required=True, help="Chave da User Story (ex.: PROJ-123)")
    parser.add_argument(
        "--mode",
        choices=["review", "prompt", "import", "publish"],
        default="review",
        help="review: gera com API da OpenAI | prompt/import: modo sem API | publish: envia ao Qase",
    )
    parser.add_argument("--epic", help="Chave do épico, se a história não tiver parent no Jira")
    parser.add_argument("--resposta", help="No import: caminho do JSON colado do chat")
    parser.add_argument("--epic-suite-id", type=int,
                        help="No publish: ID da suíte do épico que já existe no Qase (aparece na URL da pasta)")
    parser.add_argument("--dry-run", action="store_true",
                        help="No publish: mostra o que seria criado, sem chamar o Qase")
    args = parser.parse_args()

    service = AutomationService()
    revisar = ('\nRevise data/output/ e, se estiver tudo certo, '
               'defina "approved": true e rode --mode publish.')

    try:
        if args.mode == "review":
            service.gerar_documentacao(args.story, epic_key=args.epic)
            print(revisar)
            return 0

        if args.mode == "prompt":
            service.preparar_prompt(args.story, epic_key=args.epic)
            return 0

        if args.mode == "import":
            service.importar_resposta(args.story, arquivo=args.resposta)
            print(revisar)
            return 0

        doc = service.carregar_documento(args.story)
        resultado = service.publicar_no_qase(doc, dry_run=args.dry_run, epic_suite_id=args.epic_suite_id)
        print(f"\nResumo: {resultado}")
        return 1 if resultado["falhas"] else 0
    except (ConfigError, ValueError, FileNotFoundError, RuntimeError) as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
