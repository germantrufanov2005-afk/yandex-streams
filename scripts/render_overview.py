"""Render only the overview from verified stream statistics and saved chat estimates."""
import argparse
from decimal import Decimal, ROUND_HALF_UP
from html import escape
import json
from pathlib import Path
import re

from dashboard_html import Parser, groups, cards, pending_records
from reconcile_dashboard import sentiment, percentages, pct
from sync_statistics import collaboration_cards

ROOT = Path(__file__).resolve().parents[1]
MONTHS = {'apr': 'Апрель', 'may': 'Май', 'jun': 'Июнь', 'jul': 'Июль', 'aug': 'Август', 'sep': 'Сентябрь', 'oct': 'Октябрь', 'nov': 'Ноябрь', 'dec': 'Декабрь'}


def fmt(n):
    return f'{n:,}'.replace(',', ' ')


def rounded(n):
    return int(Decimal(str(n)).quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def metric(label, value, sub, accent=False):
    return f'<div class="ov-metric{ " ov-accent" if accent else ""}"><div class="ov-label">{label}</div><div class="ov-value">{value}</div><div class="ov-sub">{sub}</div></div>'


def heading(kicker, title, description=''):
    return f'<div class="ov-heading"><div class="section-label">{kicker}</div><h2>{title}</h2>{f"<p>{description}</p>" if description else ""}</div>'


def render(source):
    data = json.loads((ROOT / 'data/streams.json').read_text())
    records = data['records']
    pending = pending_records()
    last_month = MONTHS[records[-1]['group'].removeprefix('group-')].lower()
    period = f'апрель — {last_month} 2026'
    followers = data['channel_followers']
    followers_date = '.'.join(reversed(followers['as_of'].split('-')))
    followers_value = ('≈' if followers['approximate'] else '') + fmt(followers['value'])
    own = lambda key: sum(r['own'][key] for r in records if r['own'].get(key) is not None)
    timed = sum(r['own'].get('minutes') is not None for r in records)
    avg = lambda rs: sum(r['own']['average'] * r['own']['duration'] for r in rs) / sum(r['own']['duration'] for r in rs)
    collabs = []
    for r in records:
        if r['sheet_date'] < '2026-08-01':
            continue
        has_collaboration_views = any(
            Parser(html).root.find('card')[0].find('card-label')[0].text() == 'Просмотры (всего)'
            for html in collaboration_cards(r)
        )
        if has_collaboration_views:
            collabs.append(r)
    combined = 0
    partners = set()
    for r in collabs:
        for html in collaboration_cards(r):
            n = Parser(html).root.find('card')[0]
            if n.find('card-label')[0].text() == 'Просмотры (всего)':
                combined += int(re.sub(r'\D', '', n.find('card-value')[0].text()))
                for term in n.find('card-sub')[0].text().split('+')[1:]:
                    partners.add(re.sub(r'\s+\d[\d ]*$', '', term.strip()))
    collab_own = sum(r['own']['views'] for r in collabs)
    partner_views = combined - collab_own
    partner_share = rounded(partner_views / combined * 100) if combined else 0
    out = ['<div class="month-group active" id="group-overview">']
    out += [heading(period.capitalize(), 'Результаты канала Яндекса', f'Эфиров со статистикой за период — {len(records)} · показатели <strong>только нашего</strong> канала за весь период')]
    out += ['<div class="ov-kpis">',
            metric('Эфиров со статистикой' if pending else 'Эфиров', str(len(records)), period),
            metric('Просмотров', fmt(own('views')), 'на канале Яндекса' + (' · 24.12 предварительно' if any(r.get('views_pending') for r in records) else '')),
            metric('Часов просмотра', fmt(rounded(own('minutes') / 60)), f"учтено {timed} из {len(records)}" if timed < len(records) else f"{fmt(own('minutes'))} минут"),
            metric('Средний онлайн', fmt(rounded(own('average') / len(records))), f'среднее по всем эфирам'),
            metric('Фолловеров на канале', followers_value, escape(followers.get('source') or '') + ' · ' + followers_date), '</div>',
            '<p class="ov-footnote">Фолловеры — размер аудитории канала на указанную дату. Новые подписки за отдельные эфиры приведены на вкладках трансляций.</p>']
    if pending:
        out.append('<p class="ov-footnote">Для YaC Live 2 декабря доступен разбор чата на вкладке декабря. Статистика и обратная связь ожидаются; эфир пока не включён в суммарные показатели.</p>')
    out += ['<section class="ov-section" aria-labelledby="ov-collabs">',
            heading('Август — декабрь 2026', '<span id="ov-collabs">Масштаб коллабораций</span>', 'Учтены совместные эфиры, для которых есть просмотры полной записи на каналах Яндекса и партнёров.'),
            '<div class="ov-collab-kpis">',
            metric('Просмотры всех каналов', fmt(combined), 'наш канал + каналы партнёров', True),
            metric('Просмотры на каналах партнёров', fmt(partner_views), f'{partner_share}% просмотров совместных эфиров'),
            metric('Совместных эфиров', str(len(collabs)), 'с внесённой статистикой партнёров'),
            metric('Партнёрских каналов', str(len(partners)), 'уникальных каналов в этой выборке'), '</div>',
            '<div class="ov-partners">' + ''.join(f'<span>{escape(p)}</span>' for p in sorted(partners, key=str.casefold)) + '</div>',
            '<p class="ov-footnote">Общие просмотры уже включают наш канал: их нельзя прибавлять к просмотрам в верхнем блоке. Это сумма просмотров полных записей, а не уникальный охват; аудитории могут пересекаться. Коллаборации до августа в этот блок не входят.</p></section>']
    out += ['<section class="ov-section" aria-labelledby="ov-dynamics">', heading('По месяцам', '<span id="ov-dynamics">Динамика нашего канала</span>', 'Одинаковая методика за весь период · без показателей партнёров'), '<div class="ov-chart-grid">']
    buckets = [(month, [r for r in records if r['group'] == 'group-' + month]) for month in MONTHS]
    buckets = [(month, rs) for month, rs in buckets if rs]
    for key, title, unit in [('views', 'Просмотры', 'просмотров'), ('average', 'Средний онлайн', 'зрителей')]:
        values = [sum(r['own']['views'] for r in rs) if key == 'views' else rounded(avg(rs)) for _, rs in buckets]
        maximum = max(values)
        out += [f'<div class="ov-chart"><h3>{title}</h3><div class="ov-bars" role="group" aria-label="{title} по месяцам">']
        for (month, rs), value in zip(buckets, values):
            label = f'{MONTHS[month]}: {fmt(value)} {unit}, эфиров: {len(rs)}'
            out.append(f'<button type="button" class="ov-bar" onclick="switchMonth(\'{month}\')" aria-label="{label}. Открыть месяц" title="{label}"><span class="ov-bar-value">{fmt(value)}</span><span class="ov-bar-area"><span class="ov-bar-fill" style="height:{value / maximum * 100:.2f}%"></span></span><span class="ov-bar-month">{MONTHS[month]}</span><span class="ov-bar-count">{len(rs)} эф.</span></button>')
        out += ['</div></div>']
    out += ['</div><p class="ov-footnote">Просмотры суммируются. Средний онлайн рассчитан из средних значений эфиров с весом по длительности каждого эфира. Число эфиров и длительность месяцев различаются.</p></section>']
    out += ['<section class="ov-section" aria-labelledby="ov-best">', heading('Лидеры за весь период', '<span id="ov-best">Лучшие эфиры</span>', 'По показателям нашего канала · нажмите на карточку, чтобы открыть эфир'), '<div class="ov-best-grid">']
    for key, label, unit in [('views', 'Больше всего просмотров', 'просмотров'), ('peak', 'Самый высокий пиковый онлайн', 'зрителей одновременно'), ('follows', 'Больше всего новых фолловеров', 'новых фолловеров')]:
        winner = max(records, key=lambda r: r['own'][key])
        month = winner['group'].removeprefix('group-')
        idx = [r for r in records if r['group'] == winner['group']].index(winner)
        value = winner['own'][key]
        title = winner['title']
        out.append(f'<button type="button" class="ov-best" onclick="switchMonth(\'{month}\');switchTab(\'{month}\',{idx})"><span class="ov-label">{label}</span><span class="ov-value">{fmt(value)}</span><span class="ov-sub">{unit}</span><span class="ov-best-title">{escape(title)}</span><span class="ov-best-date">{winner["display_date"]}</span><span class="ov-link">Открыть эфир ↗</span></button>')
    out += ['</div></section>']
    streams = [p for gid,g in groups(source).items() if gid != 'group-overview' for p in g.find('panel') if 'Дата' in cards(p)]
    extended_methods = {'positive-engagement', 'positive-context'}
    with_chat = [p for p in streams if p.find('bar-meta') and p.attrs.get('data-chat-method') not in extended_methods]
    engagement_streams = [p for p in streams if p.attrs.get('data-chat-method') in extended_methods]
    values = percentages([sum(sentiment(p)[i] for p in with_chat) for i in range(3)])
    out += ['<section class="ov-section" aria-labelledby="ov-sentiment">', heading('Апрель — октябрь · общая реакция аудитории', '<span id="ov-sentiment">Тональность чатов</span>', f'Чаты с аналитикой · {len(with_chat) + len(engagement_streams)} из {len(records)} · результаты ноября и декабря показаны на вкладках эфиров'), '<div class="ov-sentiment">', '<div class="ov-sentiment-bars">']
    for label,color,value in zip(['Позитив','Нейтрал','Негатив'],['pos','neu','neg'],values):
        out.append(f'<div class="ov-sentiment-item"><div class="ov-sentiment-meta"><span style="color:var(--{color})">{label}</span><span style="color:var(--muted);">~{pct(value)}%</span></div><div class="ov-sentiment-track"><div style="width:{value:.1f}%;height:100%;background:var(--{color})"></div></div></div>')
    out += [f'</div><div class="ov-sentiment-context"><h3>Что означают эти доли</h3><p>Среднее процентов по {len(with_chat)} эфирам апреля–октября: каждый эфир имеет одинаковый вес. Это общая тональность чата: реакции на гостей, игру, содержание и качество эфира.</p><p>Чаты 21 апреля и 7 августа отсутствуют и не учтены. Исторические оценки за апрель–сентябрь сохранены. Для эфира 29 октября выполнены очистка и разметка сообщений. С ноября расширен учёт вовлечения; результаты по новой методике показаны на вкладках эфиров.</p></div></div></section>']
    out += ['</div>']
    old = groups(source)['group-overview']
    return source[:old.start] + '\n'.join(out) + source[old.end:]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    path = ROOT / 'index.html'
    before = path.read_text()
    after = render(before)
    if args.write:
        path.write_text(after)
        print('Updated overview only.')
    elif before != after:
        raise SystemExit('Overview is out of sync. Run with --write.')
    else:
        print('Overview agrees with stream statistics and historical sentiment.')
