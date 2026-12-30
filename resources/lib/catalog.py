# -*- coding: utf-8 -*-

import copy
import sys
import simplejson
import xbmcaddon

if sys.version_info.major >= 3:
    from urllib.request import Request, urlopen
else:
    from urllib2 import Request, urlopen

GRAPHQL_URL = 'https://api.pc-cms.tele.quebec/graphql'
PAGE_SIZE = 100
EPISODE_BATCH_SIZE = 40

PRODUCT_FIELDS = '''
  id
  title
  slug
  productType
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
    product_sets = [
        ('A à Z', 'tous-les-contenus', 'Tous les contenus disponibles.'),
        ('Séries populaires', 'series-populaires', 'Les séries les plus populaires.'),
        ('Films populaires', 'films-populaires', 'Les films les plus populaires.'),
        ('Documentaires populaires', 'documentaires-populaires',
         'Les documentaires les plus populaires.'),
        ('Séries', 'series-fiction-grand-public', 'Les séries de fiction.'),
        ('Films', 'films-fiction-grand-public', 'Les films de fiction.'),
        ('Documentaires', 'tous-documentaires', 'Tous les documentaires.'),
        ('Jeunesse', 'emissions-jeunesse', 'Les émissions jeunesse.'),
    ]
    addon = xbmcaddon.Addon()
    image = addon.getAddonInfo('path') + '/icon.png'
    fanart = addon.getAddonInfo('path') + '/fanart.jpg'
    items = []

    for title, slug, summary in product_sets:
        item_filters = copy.deepcopy(filtres)
        item_filters['content']['productSetSlug'] = slug
        items.append({
            'isDir': True,
            'nom': title,
            'url': slug,
            'image': image,
            'fanart': fanart,
            'resume': summary,
            'filtres': item_filters,
        })

    return items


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
        video = product.get('videoElement') or {}
        return {
            'title': product.get('title') or slug,
            'image': (product.get('image') or {}).get('url') or '',
            'playerId': config.get('playerId'),
            'adConfigId': config.get('ssaiConfigId'),
            'mediaId': video.get('mediaId'),
        }
    return None


def _product_item(product, filtres):
    product_type = product.get('productType')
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

    video = product.get('videoElement') or {}
    media_id = video.get('mediaId')
    if not media_id or str(media_id) == '-1':
        return None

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
