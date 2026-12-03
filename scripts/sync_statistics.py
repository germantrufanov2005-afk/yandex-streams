"""Render channel statistics and collaboration cards from data/streams.json.

Run with --write to update index.html. Without it, check synchronization.
Historical chat analysis and editorial feedback are left intact.
"""
import argparse
from html import escape
import json
from pathlib import Path
import re

from dashboard_html import groups, cards, Parser

ROOT = Path(__file__).resolve().parents[1]
OWN_LABELS = [
    ('views', 'Просмотры'), ('unique', 'Уникальные зрители'),
    ('minutes', 'Минут просмотра'), ('peak', 'Макс. онлайн'),
    ('average', 'Средний онлайн'), ('duration', 'Длительность'),
    ('follows', 'Новые фолловеры'),
]


def fmt(value):
    return f'{value:,}'.replace(',', ' ')


def card(label, value, sub=None, highlight=False):
    classes = 'card highlight' if highlight else 'card'
    small = f'<div class="card-sub">{sub}</div>' if sub else ''
    return (f'<div class="{classes}"><div class="card-label">{label}</div>'
            f'<div class="card-value">{value}</div>{small}</div>')


def collaboration_cards(record):
    """Render structured collaborations and preserve historical card markup."""
    result = []
    for html in record['historical_collaboration_cards']:
        node = Parser(html).root.find('card')[0]
        if node.find('card-label')[0].text() == 'Просмотры (всего)':
            sub = node.find('card-sub')[0].text()
            own = re.search(r'наши\s+(\d[\d ]*)', sub)
            assert own, f"Missing channel breakdown: {record['id']}"
            # Keep every partner value. Only the channel component has changed.
            partner_views = sum(int(re.sub(r'\D', '', number))
                                for number in re.findall(r'\+\s*[^+]*?\s(\d[\d ]*)(?=\+|$)', sub))
            assert partner_views > 0
            total = record['own']['views'] + partner_views
            html = re.sub(r'(<div class="card-value">)[\d ]+(</div>)',
                          lambda m: m[1] + fmt(total) + m[2], html, count=1)
            html = re.sub(r'наши\s+\d[\d ]*(?=\+)',
                          'наши ' + fmt(record['own']['views']) + ' ', html, count=1)
        result.append(html)
    collaboration = record.get('collaboration_statistics', {})
    recordings = collaboration.get('recording_views')
    if recordings:
        assert recordings['total'] == sum(e['views'] for e in recordings['entries'])
        breakdown = ' + '.join(('наши' if e['channel'] == 'yandex' else escape(e['display_name'])) + ' ' + fmt(e['views']) for e in recordings['entries'])
        result.append(card('Просмотры (всего)', fmt(recordings['total']), breakdown, highlight=True))
        if collaboration.get('peak_viewers') is not None:
            result.append(card('Макс. общий онлайн', fmt(collaboration['peak_viewers']), 'с учётом коллабораций', highlight=True))
        for entry in recordings['entries']:
            if entry['channel'] != 'yandex':
                sub = ('полная запись · ' + '.'.join(reversed(recordings['checked_on'].split('-')))
                       + f'<br><a class="co-stream-link" href="{escape(entry["url"])}" target="_blank" rel="noopener noreferrer">Смотреть запись</a>')
                analytics = next((p for p in collaboration.get('partner_analytics', []) if p['channel'] == entry['channel']), None)
                if analytics:
                    sub += '<div class="co-stream-stats"><div class="co-stream-stats-title">Прямой эфир · 2 декабря</div>'
                    for label, key in [('Просмотры', 'live_views'), ('Уник. зрители', 'unique_viewers'), ('Ср. онлайн', 'average_viewers'), ('Пик онлайна', 'peak_viewers'), ('Новые фолловеры', 'new_followers')]:
                        sub += f'<div class="co-stream-stat"><span>{label}</span><strong>{fmt(analytics[key])}</strong></div>'
                    hours, minutes = divmod(analytics['duration_minutes'], 60)
                    sub += f'<div class="co-stream-stat"><span>Длительность</span><strong>{hours} ч {minutes:02} мин</strong></div></div>'
                html = card('Просмотры · ' + escape(entry['display_name']), fmt(entry['views']), sub)
                result.append(html.replace('class="card"', 'class="card collaboration-secondary"', 1))
    return result


def statistics(record, date_card):
    collaboration = collaboration_cards(record)
    collaboration_peak = record.get('collaboration_statistics', {}).get('peak_viewers')
    own = [card(label + (' (наш канал)' if (key == 'average' and collaboration) or (key == 'peak' and collaboration_peak) else ''),
                fmt(record['own'][key]) + (' мин' if key == 'duration' else ''))
           for key, label in OWN_LABELS]
    co_streams = record.get('co_stream_views', [])
    if co_streams:
        assert OWN_LABELS[0][0] == 'views'
        assert all(c['views'] >= 0 for c in co_streams)
        total = record['own']['views'] + sum(c['views'] for c in co_streams)
        breakdown = [f"{fmt(record['own']['views'])} на Twitch"]
        breakdown += [f"{fmt(c['views'])} с ко-трансляции в {c['platform']}" for c in co_streams]
        own[0] = card('Просмотры (всего)', fmt(total), ' + '.join(breakdown))
    if record['show_chat_unique'] and record['own']['chat_unique'] is not None:
        own.append(card(record.get('chat_unique_label', 'Уник. зрители (чат)'), fmt(record['own']['chat_unique'])))
    if collaboration_peak is not None and not record.get('collaboration_statistics', {}).get('recording_views'):
        own.append(card('Пиковый онлайн с коллаборациями', fmt(collaboration_peak), 'по отчёту Twitch', highlight=True))
    if collaboration:
        note = record.get('statistics_note',
                          'Общие показатели учитывают коллаборацию. '
                          'Уникальные зрители разных каналов могут пересекаться, а пики онлайна — приходиться на разное время. '
                          'Показатели канала Яндекса приведены отдельно по сводной таблице.')
        return ('<div class="section-label">Данные стрима</div>\n'
                '<div class="cards">\n' + date_card + '\n' + '\n'.join(collaboration) + '\n</div>\n'
                '<div class="section-label">Канал Яндекса</div>\n'
                '<div class="cards cards-own">\n' + '\n'.join(own) + '\n</div>\n'
                + (f'<div class="statistics-note">{escape(note)}</div>\n' if note else ''))
    heading = 'Данные стрима · Twitch и VK' if co_streams else 'Данные стрима · канал Яндекса'
    return (f'<div class="section-label">{heading}</div>\n'
            '<div class="cards">\n' + date_card + '\n' + '\n'.join(own) + '\n</div>\n')


def reconcile(source):
    data = json.loads((ROOT / 'data/streams.json').read_text())
    by_date = {record['display_date']: record for record in data['records']}
    assert len(by_date) == len(data['records'])
    edits = []
    selected = set()
    for gid, group in groups(source).items():
        if group.attrs.get('data-statistics-pending') == 'true':
            continue
        streams = [p for p in group.find('panel') if 'Дата' in cards(p)]
        for panel in streams:
            record = by_date[cards(panel)['Дата']]
            assert record['group'] == gid
            selected.add(record['id'])
            date_node = next(c for c in panel.find('card') if c.find('card-label')[0].text() == 'Дата')
            # Replace only statistics above the first divider. Chat and feedback follow it.
            label = panel.find('section-label')[0]
            divider = next(n for n in panel.walk() if n.tag == 'hr')
            edits.append((label.start, divider.start,
                          statistics(record, source[date_node.start:date_node.end])))
        summaries = [p for p in group.find('panel') if 'Дата' not in cards(p)]
        for summary in summaries:
            records = [by_date[cards(p)['Дата']] for p in streams]
            if gid == 'group-aug':
                records = records[1:8]  # Community Cast only, not the entire month.
            totals = {key: sum(r['own'][key] for r in records)
                      for key in ['views', 'unique', 'minutes', 'duration', 'follows']}
            peak = max(r['own']['peak'] for r in records)
            for node in summary.find('card'):
                label = node.find('card-label')[0].text()
                mapping = {'Просмотры (всего)': 'views', 'Просмотры (наш канал)': 'views',
                           'Уникальные зрители': 'unique', 'Минут просмотра': 'minutes',
                           'Новые фолловеры': 'follows'}
                html = source[node.start:node.end]
                if label in mapping:
                    html = replace_value(html, fmt(totals[mapping[label]]))
                elif gid != 'group-aug' and label in ['Пиковый онлайн', 'Макс. общий онлайн']:
                    html = replace_value(html, fmt(peak)).replace('Макс. общий онлайн', 'Пиковый онлайн')
                    html = html.replace(' · коллаб', ' · канал Яндекса')
                elif gid == 'group-aug' and label == 'Просмотры (всего с коллабами)':
                    total = 0
                    for record in records:
                        for fragment in collaboration_cards(record):
                            n = Parser(fragment).root.find('card')[0]
                            if n.find('card-label')[0].text() == 'Просмотры (всего)':
                                total += int(re.sub(r'\D', '', n.find('card-value')[0].text()))
                    html = replace_value(html, fmt(total))
                if html != source[node.start:node.end]:
                    edits.append((node.start, node.end, html))
    assert len(selected) == len(data['records'])
    # Overview always covers the channel alone, across the entire period.
    overview = groups(source)['group-overview']
    text = source[overview.start:overview.end]
    follows = sum(r['own']['follows'] for r in data['records'])
    text, count = re.subn(r'(>Новых фолловеров</div>\s*<div[^>]*>)[\d ]+(</div>)',
                         lambda m: m[1] + fmt(follows) + m[2], text)
    assert count == 1 or (count == 0 and 'Фолловеров на канале</div>' in text)
    if text != source[overview.start:overview.end]:
        edits.append((overview.start, overview.end, text))
    for start, end, replacement in sorted(edits, key=lambda e: (e[0], e[1]), reverse=True):
        source = source[:start] + replacement + source[end:]
    return source


def replace_value(html, value):
    result, count = re.subn(r'(<div class="card-value[^\"]*"[^>]*>)[^<]+(</div>)',
                            lambda m: m[1] + value + m[2], html, count=1)
    assert count == 1
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    path = ROOT / 'index.html'
    before = path.read_text()
    after = reconcile(before)
    if args.write:
        path.write_text(after)
        print('Updated channel statistics; preserved collaboration cards and chat analysis.')
    elif after != before:
        raise SystemExit('Statistics differ from data/streams.json. Run with --write.')
    else:
        print('All stream statistics and derived totals agree with source data.')
