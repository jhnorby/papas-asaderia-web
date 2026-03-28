"""
Papa's Asaderia - Web-friendly Main Entry Point
Works on desktop Python and is structured to be compatible with pygbag/browser builds.
"""

import asyncio
import sys
import pygame
from core.game import Game
from core.constants import WINDOW_WIDTH, WINDOW_HEIGHT, WINDOW_TITLE, FPS


def _safe_init_audio() -> None:
    try:
        if not pygame.mixer.get_init():
            pygame.mixer.init()
    except Exception:
        # Browser/mobile environments may not allow eager audio init.
        pass


async def main():
    pygame.init()
    _safe_init_audio()

    screen = pygame.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT))
    pygame.display.set_caption(WINDOW_TITLE)
    clock = pygame.time.Clock()

    game = Game(screen)
    running = True

    while running:
        dt = clock.tick(FPS) / 1000.0

        events = pygame.event.get()
        for event in events:
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                running = False

        game.handle_events(events)
        game.update(dt)
        game.draw(screen)
        pygame.display.flip()

        # Required for pygbag/web builds.
        await asyncio.sleep(0)

    pygame.quit()
    if sys.platform != "emscripten":
        raise SystemExit


if __name__ == "__main__":
    asyncio.run(main())
