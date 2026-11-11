"""Collect the public UOL championship state; fail closed on incomplete data."""
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

SOURCE = 'https://www.uol.com.br/esporte/futebol/campeonatos/brasileirao/'
ROOT = Path(__file__).resolve().parents[1]


def parse_scoreboard(html):
    match = re.search(r'<script\b[^>]*\bid="VUELAND_STATE"[^>]*>(.*?)</script>', html, re.S)
    if not match:
        raise ValueError('UOL state missing')
    state = json.loads(match.group(1))
    championships = [v for k, v in state.items() if k.startswith('football-championship-21-')]
    championship = max(championships, key=lambda c: c['season'])
    phase = championship['phases']['data'][str(championship['currentPhase']['id'])]
    table = []
    for team_id, stats in phase['standings']['teams'].items():
        team = state['football-team-' + team_id]
        row = {key: team[key] for key in ('id', 'name', 'acronym')}
        for target, source in {'position': 'pos', 'points': 'pts', 'played': 'pl',
                               'wins': 'w', 'draws': 'd', 'losses': 'l', 'goalDiff': 'gd'}.items():
            row[target] = stats[source]
            if not isinstance(row[target], int):
                raise ValueError('Invalid standing: ' + target)
        table.append(row)
    table.sort(key=lambda t: t['position'])
    if len(table) != 20 or [t['position'] for t in table] != list(range(1, 21)):
        raise ValueError('Incomplete standings')
    path = []
    # Keep all six final rounds on the board, including completed matches.
    match_ids = {mid for ids in phase['matches']['date'].values() for mid in ids}
    for mid in match_ids:
        game = state['football-match-' + str(mid)]
        if 6 not in game['teams'].values() or game['round'] < phase['rounds']['quantity'] - 5:
            continue
        home = game['teams']['home'] == 6
        own, other = ('home', 'away') if home else ('away', 'home')
        opponent = state['football-team-' + str(game['teams'][other])]
        path.append({'id': mid, 'round': game['round'], 'opponent': opponent,
                     'isHome': home, 'venue': 'casa' if home else 'fora',
                     'isoDate': game['isoDate'], 'status': game['status'],
                     'statusLabel': game.get('statusInfo', {}).get('firstLabel', ''),
                     'corinthiansScore': game['score']['goals'][own],
                     'opponentScore': game['score']['goals'][other]})
    path.sort(key=lambda m: m['round'])
    if len(path) != 6:
        raise ValueError('Incomplete final six matches')
    return {'source': 'UOL Esporte', 'sourceUrl': SOURCE,
            'updatedAt': datetime.now(timezone.utc).isoformat(),
            'season': championship['season'], 'currentRound': phase['rounds']['current'],
            'table': table, 'corinthians': next(t for t in table if t['id'] == 6),
            'safety': next(t for t in table if t['position'] == 16), 'path': path}


def main():
    request = Request(SOURCE, headers={'User-Agent': 'Mozilla/5.0', 'Cache-Control': 'no-cache'})
    with urlopen(request, timeout=45) as response:
        data = parse_scoreboard(response.read().decode('utf-8'))
    destination = ROOT / 'data' / 'scoreboard.json'
    destination.parent.mkdir(exist_ok=True)
    destination.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('UOL collected:', data['updatedAt'], 'round', data['currentRound'])


if __name__ == '__main__':
    main()
