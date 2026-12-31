# -*- coding: utf-8 -*-
# version 3.2.2 - By dualB

import sys, xbmcgui, xbmcplugin, xbmcaddon, re, simplejson, xbmc
from . import log, catalog, cache

if sys.version_info.major >= 3:
    # Python 3 stuff
    from urllib.parse import quote_plus, unquote, quote
    from urllib.request import Request, urlopen
else:
    # Python 2 stuff
    from urllib import quote_plus, unquote, quote
    from urllib2 import Request, urlopen

ADDON = xbmcaddon.Addon()
ADDON_IMAGES_BASEPATH = ADDON.getAddonInfo('path')+'/resources/media/images/'
ADDON_FANART = ADDON.getAddonInfo('path')+'/resources/fanart.jpg'

__handle__ = int(sys.argv[1])

def peupler(filtres):
    content_filters = filtres['content']
    if content_filters.get('seasonNumber') is not None:
        items = catalog.get_season_episodes(
            content_filters['productSlug'],
            content_filters['seasonNumber'],
            filtres,
        )
        ajouterItemAuMenu(items)
    elif content_filters.get('browseCategorySlug'):
        ajouterItemAuMenu(catalog.get_category_filter_directories(
            content_filters['browseCategorySlug'],
            filtres,
        ))
    elif content_filters.get('productSlug'):
        ajouterItemAuMenu(catalog.get_collection_seasons(
            content_filters['productSlug'],
            filtres,
        ))
    elif content_filters.get('productSetSlug'):
        ajouterItemAuMenu(catalog.get_product_set_items(
            content_filters['productSetSlug'],
            filtres,
        ))
    else:
        ajouterItemAuMenu(catalog.dictOfMainDirs(filtres))
        ajouterLive()
           
def ajouterLive():
    text = 'Télé-Québec - EN DIRECT'
    liz = xbmcgui.ListItem(text)
    liz.setArt({ 'thumb' : ADDON.getAddonInfo('path')+'/resources/icon.png' } )
    liz.setInfo(  type="Video",infoLabels={"Title":'[I][COLOR cyan]'+text+'[/COLOR][/I]', "plot":'Télé-Québec en direct.'  })
    setFanart(liz,ADDON_FANART)
    entry_url = sys.argv[0] + "?url=live&mode=1"
    xbmcplugin.addDirectoryItem(
        handle=__handle__, url=entry_url, listitem=liz, isFolder=True)


def peuplerLive():
    ajouterCanalLive('telequebec', 'Télé-Québec')
    ajouterCanalLive('jeunesse', 'Télé-Québec jeunesse')


def ajouterCanalLive(channel_slug, title):
    liz = xbmcgui.ListItem(title)
    liz.setArt({'thumb': ADDON.getAddonInfo('path') + '/resources/icon.png'})
    liz.setInfo(type="Video", infoLabels={
        "Title": title,
        "Plot": title + ' en direct.',
    })
    setFanart(liz, ADDON_FANART)
    liz.setProperty('IsPlayable', 'true')
    entry_url = sys.argv[0] + '?url=' + quote_plus('live/' + channel_slug) + \
        '&sourceId=live'
    xbmcplugin.addDirectoryItem(
        handle=__handle__, url=entry_url, listitem=liz, isFolder=False)


def ajouterItemAuMenu(items):
    xbmcplugin.addSortMethod(__handle__, xbmcplugin.SORT_METHOD_LABEL_IGNORE_THE)
    xbmcplugin.addSortMethod(__handle__, xbmcplugin.SORT_METHOD_DATE)

    for item in items:
        if item['isDir'] == True:
            ajouterRepertoire(item)

        else:
            ajouterVideo(item)
            xbmc.executebuiltin('Container.SetViewMode('+str(xbmcplugin.SORT_METHOD_DATE)+')')
            #xbmc.executebuiltin('Container.SetSortDirection(0)')


def ajouterRepertoire(show):
    nom = show['nom']
    url = show['url']
    iconimage =show['image']
    resume = remove_any_html_tags(show['resume'])
    fanart = show['fanart']
    filtres = show['filtres']

    if resume=='':
        resume = unquote(ADDON.getAddonInfo('id') +' v.'+ADDON.getAddonInfo('version'))
    if ADDON.getSetting('EmissionNameInPlotEnabled') == 'true':
        resume = '[B]'+nom+'[/B][CR]' + unquote(resume)
    if iconimage=='':
        iconimage = ADDON_IMAGES_BASEPATH+'default-folder.png'

    """ function docstring """
    entry_url = sys.argv[0]+"?url="+url+\
        "&mode=1"+\
        "&filters="+quote(simplejson.dumps(filtres))

    is_it_ok = True
    liz = xbmcgui.ListItem(nom)
    liz.setArt({ 'thumb' : iconimage } )

    liz.setInfo(\
        type="Video",\
        infoLabels={\
            "Title": nom,\
            "plot":resume
        }\
    )
    setFanart(liz,fanart)

    is_it_ok = xbmcplugin.addDirectoryItem(handle=__handle__, url=entry_url, listitem=liz, isFolder=True)

    return is_it_ok

def setFanart(liz,fanart):
    if ADDON.getSetting('FanartEnabled') == 'true':
        if ADDON.getSetting('FanartEmissionsEnabled') == 'true':
            liz.setProperty('fanart_image', fanart)
        else:
            liz.setProperty('fanart_image', ADDON_FANART)
    else:
        pass


def ajouterVideo(show):
    name = show['nom']
    the_url = show['url']
    iconimage = show['image']
    finDisponibilite = show.get('endDateTxt', '')

    resume = remove_any_html_tags(show['resume'] +'[CR][CR]' + finDisponibilite)
    duree = show.get('duree', 0)
    fanart = show['fanart']
    sourceId = show.get('sourceId', '')
    premiere = show.get('startDate', '')
    annee = premiere[:4]
    episode = show.get('episodeNo', 0)
    saison = show.get('seasonNo', 0)

    is_it_ok = True
    entry_url = sys.argv[0]+"?url="+quote_plus(the_url)+"&sourceId="+(sourceId)

    if resume != '':
        if ADDON.getSetting('EmissionNameInPlotEnabled') == 'true':
            resume = '[B]'+name.lstrip()+'[/B]'+'[CR]'+resume.lstrip()
    else:
        resume = name.lstrip()

    liz = xbmcgui.ListItem(remove_any_html_tags(name))
    liz.setArt({
        'icon': ADDON_IMAGES_BASEPATH + 'default-video.png',
        'thumb': iconimage,
    })
    liz.setInfo(\
        type="Video",\
        infoLabels={\
            "Title":remove_any_html_tags(name),\
            "Plot":remove_any_html_tags(resume, False),\
            "Duration":duree,\
            "Year":annee,\
            "Premiered":premiere,\
            "Episode":episode,\
            "Season":saison}\
    )
    liz.addContextMenuItems([('Informations', 'Action(Info)')])
    setFanart(liz,fanart)
    liz.setProperty('IsPlayable', 'true')
    
    #Assumé que tous les liens sont pour Brightcove
    liz.setProperty('inputstream', 'inputstream.adaptive')
    liz.setProperty('inputstream.adaptive.manifest_type', 'mpd')
    liz.setMimeType('application/dash+xml')
    liz.setContentLookup(False)

    is_it_ok = xbmcplugin.addDirectoryItem(handle=__handle__, url=entry_url, listitem=liz, isFolder=False)
    return is_it_ok

RE_HTML_TAGS = re.compile(r'<[^>]+>')
RE_AFTER_CR = re.compile(r'\n.*')

def jouer_live(channel_slug='telequebec'):
    player_info = catalog.get_live_player_info(channel_slug)
    uri, license_url = liveStreamURL(player_info)
    title = 'Télé-Québec jeunesse' if channel_slug == 'jeunesse' \
        else 'Télé-Québec'
    item = xbmcgui.ListItem(title, path=uri)
    item.setProperty('inputstream', 'inputstream.adaptive')
    item.setProperty('inputstream.adaptive.manifest_type', 'mpd')
    item.setProperty('inputstream.adaptive.license_type',
                     'com.widevine.alpha')
    item.setProperty('inputstream.adaptive.license_key',
                     license_url +
                     '|Content-Type=application/octet-stream|R{SSM}|R')
    item.setMimeType('application/dash+xml')
    item.setContentLookup(False)
    xbmcplugin.setResolvedUrl(__handle__, True, item)


def liveStreamURL(player_info):
    config = getBrightcoveConfig(player_info['playerId'])
    video_url = 'https://edge.api.brightcove.com/playback/v1/accounts/' + \
        player_info['accountId'] + '/videos/' + \
        quote(player_info['mediaId'], safe='')
    request = Request(video_url)
    request.add_header('Accept', 'application/json;pk=' + config['key'])
    response = urlopen(request, timeout=20)
    try:
        data = simplejson.loads(response.read().decode('utf-8'))
    finally:
        response.close()

    for source in data.get('sources', []):
        key_system = (source.get('key_systems') or {}).get(
            'com.widevine.alpha') or {}
        source_url = source.get('src') or ''
        license_url = key_system.get('license_url') or ''
        if (source.get('type') == 'application/dash+xml' and
                source_url.startswith('https://') and
                license_url.startswith('https://')):
            return source_url, license_url
    raise RuntimeError('No Widevine DASH source found for Télé-Québec live')
   
def jouer_video(url,media_uid):

    if "live" in url:
        channel_slug = url.split('/', 1)[1] if url.startswith('live/') \
            else 'telequebec'
        jouer_live(channel_slug)
    else:
        path_parts = url.strip('/').split('/')
        root_product_slug = path_parts[0]
        season_number = None
        episode_number = None
        if (len(path_parts) == 3 and path_parts[1].isdigit() and
                path_parts[2].isdigit()):
            season_number = int(path_parts[1])
            episode_number = int(path_parts[2])

        player_info = catalog.get_video_player_info(
            root_product_slug,
            season_number,
            episode_number,
        )
        if not player_info:
            xbmc.executebuiltin("Notification(Aucun lien disponible,Contenu introuvable,5000)")
            return
        media_id = player_info.get('mediaId') or media_uid
        player_id = player_info.get('playerId')
        if not media_id or str(media_id) == '-1' or not player_id:
            xbmc.executebuiltin("Notification(Aucun lien disponible,Incapable d'obtenir le lien du vidéo,5000)")
            return

        uri = m3u8BC(media_id, player_id, player_info.get('adConfigId'))
        if uri:
            item = xbmcgui.ListItem(player_info['title'], path=uri)
            item.setArt({'icon': player_info['image'], 'thumb': player_info['image']})
            item.setProperty('inputstream', 'inputstream.adaptive')
            item.setProperty('inputstream.adaptive.manifest_type', 'mpd')
            item.setMimeType('application/dash+xml')
            item.setContentLookup(False)
            xbmcplugin.setResolvedUrl(__handle__,True, item)
        else:
            xbmc.executebuiltin('Notification(Aucun lien disponible,Incapable d\'obtenir le lien du vidéo,5000)')

def m3u8BC(sourceId, player_id, ad_config_id=None):
    config = getBrightcoveConfig(player_id)
    header = {'key':'Accept','value':'application/json;pk=%s'% config['key'] }
    video_ref = quote('ref:' + str(sourceId), safe='')
    url = 'https://edge.api.brightcove.com/playback/v1/accounts/6150020952001/videos/' + video_ref
    if ad_config_id:
        url += '?ad_config_id=' + quote(str(ad_config_id), safe='')
    response = cache.get_cached_content(url,True,[header])
    if not response:
        return None
    data = simplejson.loads(response)
    last = None
    for source in data.get('sources', []):
        source_type = (source.get('type') or '').lower()
        vmap = source.get('vmap') or ''
        source_url = source.get('src') or ''
        if ('dash+xml' in source_type and 'https' in vmap and
                source_url.startswith('https://')):
            last = source_url
    return last


def getBrightcoveConfig(player_id='default'):
    config_url = 'https://players.brightcove.net/6150020952001/%s_default/config.json' % player_id
    response = cache.get_cached_content(config_url, True)
    if not response:
        raise RuntimeError('Unable to load the Brightcove player configuration')
    player_config = simplejson.loads(response)
    policy_key = player_config.get('video_cloud', {}).get('policy_key')
    if not policy_key:
        raise RuntimeError('Brightcove player configuration has no policy key')
    return {'key': policy_key}



def remove_any_html_tags(text, crlf=True):
    """ function docstring """
    try:
        text = RE_HTML_TAGS.sub('', text)
        text = text.lstrip()
        if crlf == True:
            text = RE_AFTER_CR.sub('', text)
        return text
    except Exception:
        return ''

def obtenirMeilleurStream(pl,word='http'):
    maxBW = 0
    bandWidth=None
    uri = None
    res = None
    maxres = int(ADDON.getSetting("MaxResolution"))

    for line in pl.split('\n'):
        if re.search('#EXT-X',line):
            bandWidth = None
            try:
                match = re.search(r'BANDWIDTH=(\d+)',line)
                bandWidth = int(match.group(1))
                log.log('LE courant bandwitdh vaut %s' % bandWidth)
            except :
                bandWidth = None
            res = None
            try:
                match = re.search(r'RESOLUTION=\d+x(\d+)',line)
                res = int(match.group(1))
                log.log('LE résolution courante vaut %s' % res)
            except :
                res = None
        elif line.startswith(word):
            if bandWidth != None:
                if bandWidth > maxBW:
                    if res != None and res <= maxres:
                        maxBW = bandWidth
                        uri = line
    log.log('LE BITRATE CHOISI EST ________%s' % maxBW)
    return uri
