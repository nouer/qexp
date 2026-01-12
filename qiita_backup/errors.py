"""
例外定義。
"""


class QiitaBackupError(Exception):
    """本ツールの基底例外。"""


class QiitaApiError(QiitaBackupError):
    """Qiita API通信に関する例外。"""


class StateError(QiitaBackupError):
    """state.jsonの読み書き/整合性に関する例外。"""


class ExportError(QiitaBackupError):
    """記事エクスポート処理に関する例外。"""

