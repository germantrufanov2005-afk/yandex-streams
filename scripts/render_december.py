"""Render approved December statistics, chat analysis, raids and team feedback."""
import argparse
from html import escape
import json
from pathlib import Path
import re

from dashboard_html import groups, pending_records
from reconcile_dashboard import percentages, pct, render_sentiment
from sync_statistics import card, statistics, fmt

ROOT = Path(__file__).resolve().parents[1]


def recording_views(chat):
    snapshot = chat.get('recorded_broadcast_views')
    if not snapshot:
        return []
    assert snapshot['total'] == sum(e['views'] for e in snapshot['entries'])
    assert snapshot['partners_total'] == sum(e['views'] for e in snapshot['entries'] if e['channel'] != 'yandex')
    date = '.'.join(reversed(snapshot['checked_on'].split('-')))
    out = ['<hr class="divider">', '<div class="section-label" id="yac-recording-views">Просмотры записей участников</div>', '<div class="cards">',
           card('Всего на четырёх каналах',fmt(snapshot['total']),f'публичные счётчики на {date}',highlight=True)]
    for entry in snapshot['entries']:
        hours,rest = divmod(entry['duration_seconds'],3600)
        minutes = rest // 60
        sub = f'полная запись · {hours} ч {minutes:02} мин · <a href="{escape(entry["url"])}" target="_blank" rel="noopener noreferrer" style="color:var(--accent3)">Twitch</a>'
        out.append(card(escape(entry['display_name'])+' · запись',fmt(entry['views']),sub))
    out += ['</div>',f'<p class="statistics-note">На трёх каналах ко-стримеров: {fmt(snapshot["partners_total"])} просмотров полных записей.</p>',
            f'<div class="note">{escape(snapshot["note"])}</div>']
    return out


def panel(record, chat, active):
    assert chat['status'] == 'approved' and chat['stream_id'] == record['id']
    counts = [chat['counts'][k] for k in ['positive', 'neutral', 'negative']]
    assert sum(counts) == chat['retained_messages'] == chat['raw_messages'] - chat['excluded_messages']
    title = escape(record['title'])
    date = card('Дата', record['display_date'], title).replace('class="card-value"', 'class="card-value accent" style="font-size:17px"', 1)
    out = [f'<div class="panel{" active" if active else ""}" data-chat-exact="true" data-chat-method="positive-context">',
           statistics(record, date).rstrip(), '<hr class="divider">',
           f'<div class="note"><strong>{title}.</strong> Продукты и технологии Яндекса, вопросы пользователей и открытый диалог с командами сервисов. <a href="{escape(chat["url"])}" target="_blank" rel="noopener noreferrer" style="color:var(--accent3)">Смотреть запись ↗</a></div>']
    if chat['raids']:
        out.append(f'<div class="raids"><span class="raids-label">Рейды · {len(chat["raids"])}</span>')
        for raid in chat['raids']:
            h, rest = divmod(raid['offset_seconds'], 3600)
            m, s = divmod(rest, 60)
            time = f'{h}:{m:02}:{s:02}' if h else f'{m}:{s:02}'
            out.append(f'<span class="raid-pill"><span class="raid-who">{escape(raid["channel"])}</span><span class="raid-num">{fmt(raid["viewers_reported_by_twitch"])}</span><span class="raid-time">{time}</span></span>')
        total = sum(r['viewers_reported_by_twitch'] for r in chat['raids'])
        out += ['</div>', f'<p class="statistics-note">Сумма размеров рейдов по уведомлениям Twitch: {fmt(total)}. Это число не показывает уникальный приток или удержание.</p>']
    out += recording_views(chat)
    out += ['<hr class="divider">', '<div class="section-label">Тональность чата · с учётом положительного контекста</div>', '<div class="stats-row">']
    for label, n in [('Всего сообщений', chat['raw_messages']), ('После фильтрации', chat['retained_messages']), ('Исключено', chat['excluded_messages'])]:
        out.append(f'<div class="stat-pill">{label}: <span>{fmt(n)}</span></div>')
    out += ['</div>', f'<div class="note"><strong>Как считаем:</strong> {escape(chat["methodology"])}</div>']
    values = percentages(counts)
    chart = render_sentiment(values, fmt(sum(counts)))
    for value, n in zip(values, counts):
        chart = chart.replace(f'<span class="pct">≈{pct(value)}%</span>', f'<span class="pct">≈{pct(value)}% · {fmt(n)} сообщений</span>')
    out += [chart, '<details class="note"><summary>Методика и ограничения анализа</summary>',
            f'<p>{escape(chat["estimation_note"])}</p><p>{escape(chat["cleanup_note"])}</p><p>{escape(chat["limitation_note"])}</p>',
            '</details>', '<div class="section-label">О чём писали</div>', '<div class="quotes-grid">']
    for topic in chat['topics']:
        out.append(f'<div class="q-card" style="padding-left:16px"><strong>{escape(topic["title"])}</strong><p>{escape(topic["text"])}</p></div>')
    out += ['</div>', '<div class="section-label">Примеры сообщений</div>', '<div class="quotes-grid">']
    for quote in chat['quotes']:
        sign = {'pos': '+', 'neu': '○', 'neg': '−'}[quote['label']]
        out.append(f'<div class="q-card"><span class="q-badge {quote["label"]}">{sign}</span>{escape(quote["text"])}<div class="q-source">{escape(quote["caption"])}</div></div>')
    out += ['</div>', '<div class="feedback"><div class="feedback-title">Обратная связь команды</div>']
    out += [f'<p>{escape(p)}</p>' for p in chat['feedback']]
    out += ['</div>', '<details class="note"><summary>Источники и сверка показателей</summary>']
    out += [f'<p>{escape(p)}</p>' for p in chat['source_notes']]
    out += ['</details>', '</div>']
    return '\n'.join(out)


def render(source):
    data = json.loads((ROOT / 'data/streams.json').read_text())
    records = [r for r in data['records'] if r['group'] == 'group-dec']
    if not records:
        return source
    out = ['<div class="month-group" id="group-dec">', '<div class="stream-tabs">']
    for i, record in enumerate(records):
        label = record['display_date'].removesuffix(' 2026')
        out.append(f'<button class="tab{" active" if i == 0 else ""}" onclick="switchTab(\'dec\',{i})">{escape(label)} · {escape(record["title"])}</button>')
    out.append('</div>')
    for i, record in enumerate(records):
        chat = json.loads((ROOT / f'data/stream-{record["sheet_date"]}.json').read_text())
        out.append(panel(record, chat, i == 0))
    out.append('</div>')
    old = groups(source)['group-dec']
    source = source[:old.start] + '\n'.join(out) + source[old.end:]
    label = '1 стрим' if len(records) == 1 else f'{len(records)} стрима'
    source, n = re.subn(r'(onclick="switchMonth\(\'dec\'\)">)[^<]+', lambda m:m[1] + f'Декабрь · {label}', source)
    assert n == 1
    count = len(data['records']) + len(pending_records())
    return re.sub(r'Мониторинг Twitch-трансляций · \d+ стрим\w*', f'Мониторинг Twitch-трансляций · {count} стримов', source)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    path = ROOT / 'index.html'
    before = path.read_text()
    after = render(before)
    if args.write:
        path.write_text(after)
        print('Rendered approved December statistics, chat, raids and feedback.')
    elif before != after:
        raise SystemExit('December is out of sync. Run with --write.')
    else:
        print('December agrees with approved source data.')
