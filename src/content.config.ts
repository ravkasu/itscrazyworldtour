import { defineCollection, z } from 'astro:content';
import { glob } from 'astro/loaders';

const destinations = defineCollection({
  loader: glob({ pattern: '**/*.md', base: './src/content/destinations' }),
  schema: z.object({
    title: z.string(),
    place: z.string(),
    region: z.string(),
    country: z.string(),
    summary: z.string(),
    videoId: z.string(),
    videoTitle: z.string(),
    views: z.string().optional(),
    bestTime: z.string(),
    nearestAirport: z.string(),
    nearestRail: z.string().optional(),
    stayCity: z.string(),
    featured: z.boolean().default(false),
    order: z.number().default(99),
    shop: z.array(z.object({ name: z.string(), query: z.string().optional(), link: z.string().optional(), why: z.string() })).default([]),
  }),
});

export const collections = { destinations };
