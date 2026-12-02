"""Render chat-only streams without inventing missing statistics or feedback."""
import argparse,json,re
from html import escape
from pathlib import Path
from dashboard_html import groups,pending_records
from reconcile_dashboard import percentages,pct,render_sentiment
from sync_statistics import card,fmt
ROOT=Path(__file__).resolve().parents[1]

def panel(record,chat,active):
 counts=[chat['counts'][k] for k in ['positive','neutral','negative']]
 assert sum(counts)==chat['retained_messages']==chat['raw_messages']-chat['excluded_messages']
 date=card('Дата эфира',record['display_date'],escape(record['title'])).replace('class="card-value"','class="card-value accent" style="font-size:17px"',1)
 out=[f'<div class="panel{" active" if active else ""}" data-chat-exact="true" data-chat-method="model-assisted">',
 '<div class="section-label">YaC Live · разбор чата</div>','<div class="cards">',date,
 card('Длительность записи','5 ч 59 мин'),card('Статистика эфира','Ожидаем данные'),card('Обратная связь','Добавим позже'),'</div>',
 '<div class="note"><strong>Пока только чат.</strong> Просмотры, уникальные зрители, онлайн, минуты просмотра и новые фолловеры ещё не внесены. Эфир не включён в сводные показатели канала. '
 f'<a href="{escape(chat["url"])}" target="_blank" rel="noopener noreferrer" style="color:var(--accent3)">Смотреть запись ↗</a></div>']
 if chat['raids']:
  out.append('<div class="raids"><span class="raids-label">Рейды · по уведомлениям Twitch</span>')
  for r in chat['raids']:
   h,rem=divmod(r['offset_seconds'],3600);m,s=divmod(rem,60);t=f'{h}:{m:02}:{s:02}' if h else f'{m}:{s:02}'
   out.append(f'<span class="raid-pill"><span class="raid-who">{escape(r["channel"])}</span><span class="raid-num">{fmt(r["viewers_reported_by_twitch"])}</span><span class="raid-time">{t}</span></span>')
  out+=['</div>','<p class="statistics-note">Размер рейда — число участников по уведомлению Twitch; это не уникальный охват и не удержанная аудитория.</p>']
 out+=['<hr class="divider">','<div class="section-label">Эмоциональная тональность · предварительная оценка</div>',
 f'<div class="note"><strong>Статус анализа:</strong> {escape(chat["estimation_note"])} <strong>Помечено для уточнения: {fmt(chat["review_flagged"])} сообщений.</strong></div>',
 '<div class="stats-row">']
 for label,value in [('Всего сообщений',chat['raw_messages']),('После фильтрации',chat['retained_messages']),('Исключено',chat['excluded_messages'])]:
  out.append(f'<div class="stat-pill">{label}: <span>{fmt(value)}</span></div>')
 out+=['</div>',f'<div class="note"><strong>Как считаем:</strong> {escape(chat["methodology"])}</div>']
 values=percentages(counts);chart=render_sentiment(values,fmt(sum(counts)))
 for v,n in zip(values,counts):chart=chart.replace(f'<span class="pct">≈{pct(v)}%</span>',f'<span class="pct">≈{pct(v)}% · {fmt(n)} сообщений</span>')
 out+=[chart,'<details class="note"><summary>Методика, очистка и ограничения</summary>',
 f'<p>{escape(chat["cleanup_note"])}</p><p>{escape(chat["limitation_note"])}</p>',
 '<p>Модель: <a href="https://huggingface.co/seara/rubert-tiny2-russian-sentiment" target="_blank" rel="noopener noreferrer" style="color:var(--accent3)">RuBERT-tiny2 Russian Sentiment</a>. Исходные сообщения и индивидуальная разметка хранятся локально.</p></details>',
 '<div class="section-label">О чём писали</div>','<div class="quotes-grid">']
 for topic in chat['topics']:out.append(f'<div class="q-card" style="padding-left:16px"><strong>{escape(topic["title"])}</strong><p>{escape(topic["text"])}</p></div>')
 out+=['</div>','<div class="section-label">Примеры сообщений</div>','<div class="quotes-grid">']
 for q in chat['quotes']:
  sign={'pos':'+','neu':'○','neg':'−'}[q['label']]
  out.append(f'<div class="q-card"><span class="q-badge {q["label"]}">{sign}</span>{escape(q["text"])}<div class="q-source">{escape(q["caption"])}</div></div>')
 out+=['</div>','<div class="feedback"><div class="feedback-title">Обратная связь команды</div><p>Пока не добавлена. Разбор выше основан на чате зрителей.</p></div>','</div>']
 return '\n'.join(out)

def render(source):
 records=pending_records()
 months={r['group'] for r in records}
 for gid in sorted(months):
  selected=[r for r in records if r['group']==gid];month=gid.removeprefix('group-')
  out=[f'<div class="month-group" id="{gid}" data-statistics-pending="true">','<div class="stream-tabs">']
  for i,r in enumerate(selected):out.append(f'<button class="tab{" active" if i==0 else ""}" onclick="switchTab(\'{month}\',{i})">{escape(r["display_date"].removesuffix(" 2026"))} · {escape(r["title"])}</button>')
  out.append('</div>')
  for i,r in enumerate(selected):out.append(panel(r,json.loads((ROOT/'data'/r['chat_file']).read_text()),i==0))
  out.append('</div>');html='\n'.join(out)
  old=groups(source).get(gid)
  if old:source=source[:old.start]+html+source[old.end:]
  else:
   at=groups(source)['group-audience'].start;source=source[:at]+html+'\n\n'+source[at:]
   marker='</div>\n\n<!-- ═══════════════ ОБЗОР'
   assert source.count(marker)==1
   source=source.replace(marker,f'  <button class="month-tab" onclick="switchMonth(\'{month}\')">Декабрь · разбор чата</button>\n'+marker,1)
 count=len(json.loads((ROOT/'data/streams.json').read_text())['records'])+len(records)
 return re.sub(r'Мониторинг Twitch-трансляций · \d+ стрим\w*',f'Мониторинг Twitch-трансляций · {count} стримов',source)

if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--write',action='store_true');args=parser.parse_args()
 p=ROOT/'index.html';before=p.read_text();after=render(before)
 if args.write:p.write_text(after);print('Rendered chat-only streams; statistics remain missing.')
 elif before!=after:raise SystemExit('Chat-only streams out of sync. Run with --write.')
 else:print('Chat-only streams agree with saved analysis.')
