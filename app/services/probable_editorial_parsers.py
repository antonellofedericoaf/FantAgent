"""Read explicit publisher lineup cards without using unscoped player mentions."""
import json
import re
from datetime import datetime
from zoneinfo import ZoneInfo
from bs4 import BeautifulSoup

MONTHS = {name: index + 1 for index, name in enumerate(('gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre').split())}


def italian_updated_at(value):
    match = re.search(r'(\d{1,2})\s+([a-z]+)\s+(\d{4}),?\s*(?:ore\s*)?(\d{1,2}):(\d{2})', value.casefold())
    if not match or match[2] not in MONTHS:
        return None
    try:
        return datetime(int(match[3]), MONTHS[match[2]], int(match[1]), int(match[4]), int(match[5]), tzinfo=ZoneInfo('Europe/Rome')).isoformat()
    except ValueError:
        return None


def publication_timestamp(soup, key):
    # A SportsEvent's <time> is the kickoff, not the publication timestamp.
    for selector in ('meta[property="article:modified_time"]', 'meta[property="article:published_time"]', 'time[itemprop="dateModified"][datetime]', 'time[itemprop="datePublished"][datetime]'):
        node = soup.select_one(selector)
        if node:
            return node.get('content') or node.get('datetime')
    if key == 'gazzetta':
        for heading in soup.select('.box-championship__header h3, .box-championship__header h2'):
            stamp = italian_updated_at(heading.get_text(' ', strip=True))
            if stamp:
                return stamp
    return None


def parse_gazzetta(html):
    result = []
    for card in BeautifulSoup(html, 'html.parser').select('.bck-box-match-details'):
        names = [card.select_one('.details-team.is--' + side + ' .details-team__name') for side in ('home', 'away')]
        if not all(names):
            continue
        modules = re.findall(r'Modulo:\s*([1-5](?:-[1-5]){2,4})', card.get_text(' ', strip=True))
        teams = []
        for index, side in enumerate(('home', 'away')):
            players = card.select('.lineup-team.is--' + side + ' .lineup-team__lineup-list .lineup-team__name')
            teams.append({'team': names[index].get_text(' ', strip=True), 'formation': modules[index] if len(modules) == 2 else None,
                          'starters': [{'player': p.get_text(' ', strip=True), 'status': 'starter'} for p in players], 'ballots': []})
        updated = card.select_one('.lastUpdate')
        result.append({'home_team': teams[0]['team'], 'away_team': teams[1]['team'], 'teams': teams,
                       'published_at': italian_updated_at(updated.get_text(' ', strip=True)) if updated else None})
    return result


def parse_fantacalcio(html):
    result = []
    for card in BeautifulSoup(html, 'html.parser').select('li.match-item'):
        names = [card.select_one('.match-pill .team-' + side + ' .team-name') for side in ('home', 'away')]
        if not all(names):
            continue
        teams = []
        for team_card in card.select('.team-card'):
            name = team_card.select_one('header .team-name')
            module = team_card.select_one('header .team-formation')
            if not name:
                continue
            players = []
            for item in team_card.select('.player-list.starters > .player-item'):
                player = item.select_one('.player-name')
                chance = item.select_one('[aria-valuenow]')
                if player:
                    row = {'player': player.get_text(' ', strip=True), 'status': 'starter'}
                    if chance and re.fullmatch(r'\d{1,3}', chance['aria-valuenow']):
                        row['published_probability'] = int(chance['aria-valuenow'])
                    players.append(row)
            teams.append({'team': name.get_text(' ', strip=True), 'formation': module.get_text(' ', strip=True) if module else None,
                          'starters': players, 'ballots': []})
        result.append({'home_team': names[0].get_text(' ', strip=True), 'away_team': names[1].get_text(' ', strip=True), 'teams': teams})
    return result
