# -*- coding: utf-8 -*-
# version 3.2.2 - By dualB

import xbmcaddon, os, xbmcvfs, time, sys
from . import log, html

ADDON = xbmcaddon.Addon()

ADDON_CACHE_BASEDIR = os.path.join(xbmcvfs.translatePath(ADDON.getAddonInfo('path')), ".cache")
ADDON_CACHE_TTL = float(ADDON.getSetting('CacheTTL').replace("0", ".5").replace("73", "0"))

if not os.path.exists(ADDON_CACHE_BASEDIR):
    os.makedirs(ADDON_CACHE_BASEDIR)

if sys.version >= "2.5":
    from hashlib import md5 as _hash
else:
    from md5 import new as _hash


def is_cached_content_expired(last_update):
    """ function docstring """
    expired = time.time() >= (last_update + (ADDON_CACHE_TTL * 60**2))
    return expired


def get_cached_content(path,verified=True,headers=[],use_cache=True):
    """ function docstring """
    content = None
    try:
        if not use_cache:
            log.log('Lecture en ligne sans cache du contenu suivant :' + path)
            content = html.get_url_txt(path,verified,headers)
            if sys.version_info.major >= 3 and isinstance(content, bytes):
                content = content.decode('utf-8')
            return content

        filename = get_cached_filename(path)
        if os.path.exists(filename) and not is_cached_content_expired(os.path.getmtime(filename)):
            log.log('Lecture en CACHE du contenu suivant :' + path)
            with open(filename, 'rb') as cache_file:
                content = cache_file.read()
            if sys.version_info.major >= 3:
                content = content.decode('utf-8')
        else:
            log.log('Lecture en LIGNE du contenu suivant :' + path)
            content = html.get_url_txt(path,verified,headers)
            if sys.version_info.major >= 3 and isinstance(content, bytes):
                content = content.decode('utf-8')
            if len(content)>0:
                try:
                    cache_content = content.encode('utf-8') \
                        if sys.version_info.major >= 3 else content
                    with open(filename, 'wb') as cache_file:
                        cache_file.write(cache_content)
                except Exception:
                    log.log('Impossible d ecrire le contenu pour le conserver en cache')

    except Exception:
        log.log('ERREUR - Impossible de trouver le contenu suivant :' + path)
        return None
    return content

def get_cached_filename(path):
    """ function docstring """
    cache_key = repr(path)
    if sys.version_info.major >= 3:
        cache_key = cache_key.encode('utf-8')
    filename = "%s" % _hash(cache_key).hexdigest()
    return os.path.join(ADDON_CACHE_BASEDIR, filename)
