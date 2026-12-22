#!/usr/bin/env python3
"""Entrypoint wrapper for Whale's independent WPE/Cog audit module."""

from media_center.wpe_audit.__main__ import main


if __name__ == "__main__":
    raise SystemExit(main())
