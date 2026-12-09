"""Учебная экспертная система для оценки заявок на кредит."""
import argparse
import json
from operator import eq, ge, lt
from pathlib import Path
from tempfile import NamedTemporaryFile

RULES_PATH = Path(__file__).with_name("rules.json")
OPERATORS = {"<": lt, ">=": ge, "==": eq}
OUTCOMES = {"approve": "одобрить", "reject": "отказать", "review": "дополнительная проверка"}
FACTS = {
    "income_band": {"low", "medium", "high"},
    "tenure_band": {"short", "sufficient"},
    "decision": set(OUTCOMES),
}
NUMBERS = {"income", "months"}


def validate_rules(rules):
    if not isinstance(rules, list) or not rules:
        raise ValueError("Ожидается непустой список правил.")
    fields = {"id", "priority", "when", "set", "explanation"}
    ids = set()
    for rule in rules:
        if not isinstance(rule, dict) or set(rule) != fields:
            raise ValueError("Некорректные поля правила.")
        rule_id = rule["id"]
        if not isinstance(rule_id, str) or not rule_id.strip() or rule_id in ids:
            raise ValueError("Номер правила должен быть непустым и уникальным.")
        ids.add(rule_id)
        if type(rule["priority"]) is not int:
            raise ValueError("Приоритет должен быть целым числом.")
        if not isinstance(rule["explanation"], str) or not rule["explanation"].strip():
            raise ValueError("Укажи пояснение правила.")
        action = rule["set"]
        if not isinstance(action, list) or len(action) != 2:
            raise ValueError("Укажи выходной факт и его значение.")
        output, value = action
        if not isinstance(output, str) or not isinstance(value, str):
            raise ValueError("Выходной факт и значение должны быть строками.")
        if value not in FACTS.get(output, ()):
            raise ValueError("Недопустимый выходной факт или значение.")
        groups = rule["when"]
        if not isinstance(groups, list) or not groups:
            raise ValueError("У правила должна быть хотя бы одна группа условий.")
        allowed = NUMBERS | (set(FACTS) - {"decision"} if output == "decision" else set())
        for group in groups:
            if not isinstance(group, list) or not group:
                raise ValueError("Группа условий должна быть непустой.")
            for condition in group:
                if not isinstance(condition, list) or len(condition) != 3:
                    raise ValueError("Укажи факт, оператор сравнения и значение.")
                name, op, expected = condition
                if not isinstance(name, str) or name not in allowed or op not in ("<", ">=", "=="):
                    raise ValueError("Недопустимое условие.")
                if name in NUMBERS:
                    if type(expected) is not int or expected < 0:
                        raise ValueError("Порог должен быть неотрицательным целым числом.")
                elif op != "==" or not isinstance(expected, str) or expected not in FACTS[name]:
                    raise ValueError("Категорию можно сравнить только с допустимым значением.")


def load_rules(path):
    rules = json.loads(path.read_text(encoding="utf-8"))
    validate_rules(rules)
    return rules


def add_rule(path, rule):
    rules = [*load_rules(path), rule]
    validate_rules(rules)
    # Сначала пишем временный файл, затем целиком заменяем JSON.
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            json.dump(rules, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        except OSError:
            handle.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def validate_input(income, months):
    if type(income) is not int or type(months) is not int or income < 0 or months < 0:
        raise ValueError("Доход и стаж должны быть неотрицательными целыми числами.")
    if income > 2**63 - 1 or months > 2**31 - 1:
        raise ValueError("Доход или стаж превышает допустимый диапазон.")


def assess(income, months, rules):
    validate_input(income, months)
    memory = {"income": income, "months": months}
    applied_rules = []
    ordered = sorted(rules, key=lambda rule: rule["priority"], reverse=True)
    # Сначала появляются промежуточные факты, затем итоговое решение.
    for output in FACTS:
        for rule in ordered:
            if rule["set"][0] != output:
                continue
            if any(all(name in memory and OPERATORS[op](memory[name], value)
                       for name, op, value in group) for group in rule["when"]):
                memory[output] = rule["set"][1]
                applied_rules.append(rule)
                break
    if "decision" not in memory:
        raise ValueError("База правил не покрывает эту заявку.")
    return memory["decision"], applied_rules


def show_assessment(income, months, path):
    decision, trace = assess(income, months, load_rules(path))
    print(f"Факты: доход {income} ₽/мес., стаж {months} мес.")
    for rule in trace:
        print(f"{rule['id']} — {rule['explanation']}")
    print(f"Учебная рекомендация: {OUTCOMES[decision]}.")


def input_facts():
    income = int(input("Доход в рублях в месяц: "))
    months = int(input("Стаж в месяцах: "))
    validate_input(income, months)
    return income, months


def input_rule():
    print("Добавление решающего правила по доходу или стажу.")
    rule_id = input("Номер правила: ").strip()
    field = input("Факт (income — доход, months — стаж): ").strip()
    if field not in NUMBERS:
        raise ValueError("Выбери income или months.")
    op = input("Оператор (<, >=, ==): ").strip()
    value = int(input("Порог: "))
    decision = input("Решение (approve, reject, review): ").strip()
    priority = int(input("Приоритет (исходные правила имеют 0): "))
    explanation = input("Пояснение: ").strip()
    return {"id": rule_id, "priority": priority, "when": [[[field, op, value]]],
            "set": ["decision", decision], "explanation": explanation}


def menu(path):
    print("Экспертная система оценки кредитных заявок. Учебный режим.")
    while True:
        print("\n1 — ручной ввод | 2 — оценить из БД | 3 — добавить правило\n"
              "4 — создать учебную заявку в БД | 0 — выход")
        try:
            choice = input("Выбор: ").strip()
            if choice == "0":
                return
            if choice == "1":
                show_assessment(*input_facts(), path)
            elif choice == "2":
                from bank5.credit_data import read_application
                application_id = int(input("ID заявки: "))
                income, months = read_application(application_id)
                print(f"Источник: PostgreSQL, заявка №{application_id}.")
                show_assessment(income, months, path)
            elif choice == "3":
                rule = input_rule()
                add_rule(path, rule)
                print(f"Правило {rule['id']} сохранено в {path.name}.")
            elif choice == "4":
                from bank5.credit_data import create_application
                customer_id = int(input("ID клиента из ЛР №5: "))
                application_id = create_application(customer_id, *input_facts())
                print(f"Учебная заявка №{application_id} сохранена в PostgreSQL.")
            else:
                print("Выбери пункт из меню.")
        except (ValueError, OSError) as exc:
            print(f"Ошибка: {exc}")
        except (EOFError, KeyboardInterrupt):
            print()
            return


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rules", type=Path, default=RULES_PATH, help="Путь к базе правил")
    args = parser.parse_args()
    menu(args.rules)


if __name__ == "__main__":
    main()
