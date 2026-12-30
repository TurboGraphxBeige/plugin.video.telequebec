# -*- coding: utf-8 -*-

SEASON = 'Saison'
EPISODE = 'Episode'
LABEL = 'label'

FILTRES = (
    '{"content":{"genreId":"","mediaBundleId":-1,"productSetSlug":"",'
    '"productSlug":"","seasonNumber":null},"show":{"' + SEASON +
    '":"","' + EPISODE + '":"","' + LABEL +
    '":""},"fullNameItems":[],"sourceId":""}'
)


def getImage(url, width, height):
    if not url:
        return ''
    return url.replace('{w}', str(width)).replace('{h}', str(height))

