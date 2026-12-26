import { render } from '@testing-library/react'
import { existsSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'
import { DishPhoto } from '../components/DishPhoto'

// Read, not imported: the website is also built where the backend folder is absent.
const map = JSON.parse(readFileSync('../backend/app/data/dish_photos.json', 'utf8')) as { photos: Record<string, string[]>; combos: Record<string, string[]> }, all = map.photos, combos = map.combos
const srcs = (c: HTMLElement) => [...c.querySelectorAll('img')].map((i) => i.getAttribute('src'))

describe('photos by dish id', () => {
  it('shows what the server sent for that dish, whatever its name resembles', () => {
    const { container } = render(<DishPhoto photos={['/images/food/dishes/fish-fry.webp']} name="Paneer Butter Masala" />)
    expect(srcs(container)).toEqual(['/images/food/dishes/fish-fry-480.webp'])
  })
  it('says there is no photo when the server has none, and does not look for a similar name', () => {
    const { container, getByTitle } = render(<DishPhoto photos={[]} name="Masala Dosa" />)
    expect(srcs(container)).toEqual([])
    expect(getByTitle('No photo yet')).toBeInTheDocument()
  })
  it('shows the parts of a meal deal in the cart too, where there is no description', () => {
    const { container } = render(<DishPhoto photos={['/a.webp', '/b.webp']} category="Combo Meal" name="Burger Combo" />)
    expect(srcs(container)).toEqual(['/a-480.webp', '/b-480.webp'])
  })
  it('covers all 3,000 official dishes, one photo each, and every file exists in both sizes', () => {
    const ids = Object.values(all).flat(), official = ids.filter((i) => /^D\d{4}$/.test(i))
    expect(official).toHaveLength(3000)
    expect(new Set(ids).size).toBe(ids.length)
    const files = [...new Set([...Object.keys(all), ...Object.values(combos).flat()])]
    expect(files.filter((f) => !existsSync(join('public', f)) || !existsSync(join('public', f.replace('.webp', '-480.webp'))))).toEqual([])
  })
  it('loads pictures lazily', () => {
    const { container } = render(<DishPhoto photos={['/a.webp']} name="x" />)
    expect(container.querySelector('img')!.getAttribute('loading')).toBe('lazy')
  })
})
