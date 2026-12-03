from collections import deque


def solution(storage, requests):
  n, m = len(storage), len(storage[0])
  grid = [["."] * (m + 2) for _ in range(n + 2)]
  for i in range(n):
    for j in range(m):
      grid[i + 1][j + 1] = storage[i][j]

  dr = ((0, 1), (0, -1), (1, 0), (-1, 0))

  def get_outside_empty():
    visited = [[False] * (m + 2) for _ in range(n + 2)]
    visited[0][0] = True
    q = deque([(0, 0)])

    while q:
      x, y = q.popleft()
      for dx, dy in dr:
        nx, ny = x + dx, y + dy
        if 0 <= nx < n + 2 and 0 <= ny < m + 2:
          if not visited[nx][ny] and grid[nx][ny] == ".":
            visited[nx][ny] = True
            q.append((nx, ny))
    return visited

  for req in requests:
    target = req[0]

    if len(req) == 1:
      outside = get_outside_empty()
      to_remove = []

      for i in range(1, n + 1):
        for j in range(1, m + 1):
          if grid[i][j] == target:
            for dx, dy in dr:
              if outside[i + dx][j + dy]:
                to_remove.append((i, j))
                break

      for x, y in to_remove:
        grid[x][y] = "."
    else:
      for i in range(1, n + 1):
        for j in range(1, m + 1):
          if grid[i][j] == target:
            grid[i][j] = "."

  remaining = 0
  for i in range(1, n + 1):
    for j in range(1, m + 1):
      if grid[i][j] != ".":
        remaining += 1

  return remaining