import { serve } from './fixture.mjs'
const { url } = await serve()
console.log('Read-only dashboard fixture at ' + url)
