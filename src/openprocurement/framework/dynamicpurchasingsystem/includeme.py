from logging import getLogger

LOGGER = getLogger("openprocurement.framework.dynamicpurchasingsystem")


def includeme(config):
    LOGGER.info("Init framework.dynamicpurchasingsystem plugin.")
    config.scan("openprocurement.framework.dynamicpurchasingsystem.procedure.views")
