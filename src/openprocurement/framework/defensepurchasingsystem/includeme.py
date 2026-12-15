from logging import getLogger

LOGGER = getLogger("openprocurement.framework.defensepurchasingsystem")


def includeme(config):
    LOGGER.info("Init framework.defensepurchasingsystem plugin.")
    config.scan("openprocurement.framework.defensepurchasingsystem.procedure.views")
