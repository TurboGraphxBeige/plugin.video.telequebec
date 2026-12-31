# -*- coding: utf-8 -*-

import copy
import sys
import simplejson
import xbmcaddon
from . import cache

if sys.version_info.major >= 3:
    from html.parser import HTMLParser
    from urllib.request import Request, urlopen
    from urllib.parse import urlsplit
else:
    from HTMLParser import HTMLParser
    from urllib2 import Request, urlopen
    from urlparse import urlsplit

GRAPHQL_URL = 'https://api.pc-cms.tele.quebec/graphql'
SITE_URL = 'https://telequebec.tv'
PAGE_SIZE = 100
EPISODE_BATCH_SIZE = 40

PRODUCT_FIELDS = '''
  id
  title
  slug
  externalKey
  productType
  availabilityStatus
  duration
  shortSummary
  originalAiringDate
  seasonNumber
  episodeNumber
  image(type: LANDSCAPE_WITHOUT_LOGO_IMAGE, size: { width: 450 }) {
    url
  }
  collection {
    slug
    title
  }
  videoElement {
    __typename
    ... on Video {
      mediaId
      duration
    }
  }
'''

PRODUCT_SET_QUERY = '''
query ProductSetItems($slug: String!, $page: Int!, $limit: Int!) {
  productSetBySlug(slug: $slug) {
    paginatedItems(page: $page, limit: $limit) {
      metadata {
        nextPage
      }
      entries {
        product {
          %s
        }
      }
    }
  }
}
''' % PRODUCT_FIELDS

COLLECTION_QUERY = '''
query ProductSeasons($slug: String!) {
  productByRootProductSlug(rootProductSlug: $slug) {
    title
    seasons {
      seasonNumber
      episodeCount
    }
  }
}
'''

SEASON_QUERY = '''
query ProductSeason($slug: String!, $season: Int!) {
  productByRootProductSlug(rootProductSlug: $slug, seasonNumber: $season) {
    title
    episodeCount
  }
}
'''

VIDEO_PLAYER_QUERY = '''
query VideoPlayerInfo($slug: String!, $season: Int, $episode: Int) {
  videoPlayerPage(
    rootProductSlug: $slug
    seasonNumber: $season
    episodeNumber: $episode
  ) {
    blocks {
      ... on ArtisanBlocksVideoPlayer {
        blockConfiguration {
          playerId
          ssaiConfigId
          product {
            title
            image(type: LANDSCAPE_WITHOUT_LOGO_IMAGE, size: { width: 320 }) {
              url
            }
            externalKey
            videoElement {
              __typename
              ... on Video {
                mediaId
              }
            }
          }
        }
      }
    }
  }
}
'''


def _graphql(query, variables):
    request_data = simplejson.dumps({
        'query': query,
        'variables': variables,
    }).encode('utf-8')
    request = Request(GRAPHQL_URL, data=request_data)
    request.add_header('Content-Type', 'application/json')
    request.add_header('x-platform-type', 'WEB')
    response = urlopen(request, timeout=20)
    try:
        payload = simplejson.loads(response.read().decode('utf-8'))
    finally:
        response.close()

    if payload.get('errors'):
        messages = [error.get('message', 'Unknown GraphQL error')
                    for error in payload['errors']]
        raise RuntimeError('Télé-Québec catalog request failed: ' + '; '.join(messages))
    return payload['data']


def dictOfMainDirs(filtres):
    categories = _get_browse_categories()
    addon = xbmcaddon.Addon()
    image = addon.getAddonInfo('path') + '/icon.png'
    fanart = addon.getAddonInfo('path') + '/fanart.jpg'
    items = []
    for category in categories:
        item_filters = copy.deepcopy(filtres)
        item_filters['content']['browseCategorySlug'] = category['slug']
        items.append({
            'isDir': True,
            'nom': category['title'],
            'url': category['slug'],
            'image': image,
            'fanart': fanart,
            'resume': 'Parcourir les filtres de la catégorie ' + category['title'],
            'filtres': item_filters,
        })
    return items


def get_category_filter_directories(slug, filtres):
    page_url = SITE_URL + '/section/' + slug
    page = cache.get_cached_content(page_url)
    if not page:
        raise RuntimeError('Unable to load Télé-Québec category: ' + slug)

    marker = 'window.__reactRouterContext.streamController.enqueue('
    marker_position = page.find(marker)
    if marker_position < 0:
        raise RuntimeError('Unable to read Télé-Québec category data: ' + slug)

    encoded_state, _ = simplejson.JSONDecoder().raw_decode(
        page, marker_position + len(marker))
    state = _decode_router_state(simplejson.loads(encoded_state))
    layout = state.get('loaderData', {}).get('routes/showcase/layout', {})
    banner = layout.get('showcaseBannerBlock', {}).get('block', {})
    product_sets = banner.get('productSets')
    if product_sets is None:
        raise RuntimeError('Télé-Québec category has no filter data: ' + slug)
    if not product_sets:
        return _get_category_content_items(layout, filtres)

    addon = xbmcaddon.Addon()
    image = addon.getAddonInfo('path') + '/icon.png'
    fanart = addon.getAddonInfo('path') + '/fanart.jpg'
    items = []
    for product_set in product_sets:
        product_set_slug = product_set.get('slug')
        title = product_set.get('title')
        if not product_set_slug or not title:
            continue
        item_filters = copy.deepcopy(filtres)
        item_filters['content'].pop('browseCategorySlug', None)
        item_filters['content']['productSetSlug'] = product_set_slug
        items.append({
            'isDir': True,
            'nom': title,
            'url': product_set_slug,
            'image': image,
            'fanart': fanart,
            'resume': '',
            'filtres': item_filters,
        })
    return items


def _get_category_content_items(layout, filtres):
    item_filters = copy.deepcopy(filtres)
    item_filters['content'].pop('browseCategorySlug', None)
    slugs = []
    seen_slugs = set()
    for page_block in layout.get('pageBlocks', []):
        block = page_block.get('block') or {}
        product_set = block.get('productSet') or {}
        slug = product_set.get('slug')
        if slug and slug not in seen_slugs:
            seen_slugs.add(slug)
            slugs.append(slug)

    items = []
    seen_items = set()
    for slug in slugs:
        for item in get_product_set_items(slug, item_filters):
            key = (item['isDir'], item.get('url') if item['isDir']
                   else item.get('sourceId'))
            if key not in seen_items:
                seen_items.add(key)
                items.append(item)
    return items


def _get_browse_categories():
    page = cache.get_cached_content(SITE_URL + '/parcourir')
    if not page:
        raise RuntimeError('Unable to load Télé-Québec browse page')

    parser = _BrowseCategoryParser()
    parser.feed(page)
    if not parser.categories:
        raise RuntimeError('Unable to read categories from Télé-Québec browse page')
    return parser.categories


class _BrowseCategoryParser(HTMLParser):
    def __init__(self):
        HTMLParser.__init__(self)
        self.categories = []
        self.seen_slugs = set()

    def handle_starttag(self, tag, attrs):
        if tag != 'a':
            return
        attributes = dict(attrs)
        path = urlsplit(attributes.get('href', '')).path.strip('/').split('/')
        if len(path) != 2 or path[0] != 'section' or path[1] in self.seen_slugs:
            return
        title = attributes.get('data-tq_item_name') or path[1]
        self.seen_slugs.add(path[1])
        self.categories.append({'title': title, 'slug': path[1]})


def _decode_router_state(encoded_state):
    values = encoded_state
    decoded = {}

    def resolve_reference(value):
        if type(value) is int:
            if value < 0:
                return None
            return resolve_index(value)
        return value

    def resolve_index(index):
        if index in decoded:
            return decoded[index]
        value = values[index]
        if isinstance(value, dict):
            result = {}
            decoded[index] = result
            for key, item in value.items():
                if key.startswith('_') and key[1:].isdigit():
                    result[resolve_index(int(key[1:]))] = resolve_reference(item)
            return result
        if isinstance(value, list):
            result = []
            decoded[index] = result
            result.extend(resolve_reference(item) for item in value)
            return result
        decoded[index] = value
        return value

    return resolve_index(0)


def get_live_player_info(channel_slug):
    if channel_slug not in ('telequebec', 'jeunesse'):
        raise ValueError('Unknown Télé-Québec live channel: ' + channel_slug)

    page = cache.get_cached_content(
        SITE_URL + '/regarder/en-direct/' + channel_slug, use_cache=False)
    if not page:
        raise RuntimeError('Unable to load Télé-Québec live player: ' +
                           channel_slug)

    marker = 'window.__reactRouterContext.streamController.enqueue('
    marker_position = page.find(marker)
    if marker_position < 0:
        raise RuntimeError('Unable to read Télé-Québec live player data: ' +
                           channel_slug)

    encoded_state, _ = simplejson.JSONDecoder().raw_decode(
        page, marker_position + len(marker))
    state = _decode_router_state(simplejson.loads(encoded_state))
    for route_data in state.get('loaderData', {}).values():
        if not isinstance(route_data, dict):
            continue
        for block in route_data.get('blocks', []):
            if block.get('blockType') != 'LIVE_PLAYER':
                continue
            config = block.get('block') or {}
            account_id = config.get('brightcoveAccountId')
            player_id = config.get('brightcovePlayerId')
            media_id = config.get('brightcoveMediaId')
            if account_id and player_id and media_id:
                return {
                    'accountId': str(account_id),
                    'playerId': str(player_id),
                    'mediaId': str(media_id),
                }

    raise RuntimeError('Télé-Québec live player data is incomplete: ' +
                       channel_slug)


def get_product_set_items(slug, filtres):
    items = []
    page = 1
    while page is not None:
        data = _graphql(PRODUCT_SET_QUERY, {
            'slug': slug,
            'page': page,
            'limit': PAGE_SIZE,
        })
        product_set = data.get('productSetBySlug')
        if product_set is None:
            raise RuntimeError('Télé-Québec collection not found: ' + slug)

        page_data = product_set['paginatedItems']
        for entry in page_data['entries']:
            product = entry.get('product')
            if product:
                item = _product_item(product, filtres)
                if item:
                    items.append(item)
        page = page_data['metadata'].get('nextPage')

    return items


def get_collection_seasons(slug, filtres):
    data = _graphql(COLLECTION_QUERY, {'slug': slug})
    collection = data.get('productByRootProductSlug')
    if collection is None:
        raise RuntimeError('Télé-Québec collection not found: ' + slug)

    addon = xbmcaddon.Addon()
    image = addon.getAddonInfo('path') + '/icon.png'
    fanart = addon.getAddonInfo('path') + '/fanart.jpg'
    items = []
    for season in sorted(
            collection['seasons'],
            key=lambda item: item.get('seasonNumber') or 0):
        season_number = season.get('seasonNumber')
        if season_number is None:
            continue
        item_filters = copy.deepcopy(filtres)
        item_filters['content']['productSlug'] = slug
        item_filters['content']['seasonNumber'] = season_number
        items.append({
            'isDir': True,
            'nom': 'Saison ' + str(season_number),
            'url': slug,
            'image': image,
            'fanart': fanart,
            'resume': '',
            'filtres': item_filters,
        })
    return items


def get_season_episodes(slug, season_number, filtres):
    season = _graphql(SEASON_QUERY, {
        'slug': slug,
        'season': season_number,
    }).get('productByRootProductSlug')
    if season is None:
        raise RuntimeError('Télé-Québec season not found: %s (%s)' %
                           (slug, season_number))

    episode_count = season.get('episodeCount') or 0
    items = []
    start = 1
    while start <= episode_count:
        end = min(start + EPISODE_BATCH_SIZE - 1, episode_count)
        aliases = []
        for episode_number in range(start, end + 1):
            aliases.append(
                'episode_%s: productByRootProductSlug('
                'rootProductSlug: $slug, seasonNumber: $season, '
                'episodeNumber: %s) { %s }' %
                (episode_number, episode_number, PRODUCT_FIELDS)
            )
        query = ('query SeasonEpisodes($slug: String!, $season: Int!) { %s }'
                 % ' '.join(aliases))
        data = _graphql(query, {
            'slug': slug,
            'season': season_number,
        })
        for episode_number in range(start, end + 1):
            product = data.get('episode_%s' % episode_number)
            if product:
                item = _product_item(product, filtres)
                if item:
                    items.append(item)
        start = end + 1

    return items


def get_video_player_info(slug, season_number=None, episode_number=None):
    data = _graphql(VIDEO_PLAYER_QUERY, {
        'slug': slug,
        'season': season_number,
        'episode': episode_number,
    })
    page = data.get('videoPlayerPage')
    if page is None:
        return None
    for block in page.get('blocks', []):
        config = block.get('blockConfiguration')
        if not config:
            continue
        product = config.get('product') or {}
        return {
            'title': product.get('title') or slug,
            'image': (product.get('image') or {}).get('url') or '',
            'playerId': config.get('playerId'),
            'adConfigId': config.get('ssaiConfigId'),
            'mediaId': _product_media_id(product),
        }
    return None


def _product_media_id(product):
    video = product.get('videoElement') or {}
    media_id = video.get('mediaId')
    if not media_id or str(media_id) == '-1':
        media_id = product.get('externalKey')
    return media_id


def _product_item(product, filtres):
    product_type = product.get('productType')
    if (product_type != 'COLLECTION' and
            product.get('availabilityStatus') == 'NOT_AVAILABLE'):
        return None

    title = product.get('title') or 'Untitled'
    image = (product.get('image') or {}).get('url') or ''
    summary = product.get('shortSummary') or ''
    slug = product.get('slug') or str(product['id'])
    item_filters = copy.deepcopy(filtres)
    item_filters['content'].pop('seasonNumber', None)

    if product_type == 'COLLECTION':
        item_filters['content']['productSlug'] = slug
        item_filters['content'].pop('seasonNumber', None)
        return {
            'isDir': True,
            'nom': title,
            'url': slug,
            'image': image,
            'fanart': image,
            'resume': summary,
            'filtres': item_filters,
        }

    media_id = _product_media_id(product)
    if not media_id or str(media_id) == '-1':
        return None

    video = product.get('videoElement') or {}
    collection = product.get('collection') or {}
    playback_url = slug
    if (product_type == 'EPISODE' and collection.get('slug') and
            product.get('seasonNumber') is not None and
            product.get('episodeNumber') is not None):
        playback_url = '%s/%s/%s' % (
            collection['slug'],
            product['seasonNumber'],
            product['episodeNumber'],
        )
    return {
        'isDir': False,
        'nom': title,
        'nomComplet': title,
        'nomDuShow': collection.get('title') or title,
        'url': playback_url,
        'image': image,
        'fanart': image,
        'resume': summary,
        'duree': product.get('duration') or video.get('duration') or 0,
        'startDate': product.get('originalAiringDate') or '',
        'endDateTxt': '',
        'seasonNo': product.get('seasonNumber') or 0,
        'episodeNo': product.get('episodeNumber') or 0,
        'sourceId': media_id,
        'categoryType': product_type or '',
    }


def getImage(url, width, height):
    if not url:
        return ''
    return url.replace('{w}', str(width)).replace('{h}', str(height))
