import { describe, it, expect } from 'vitest';
import { extractPythonBlock, extractTsBlock, createCodeBlock } from '../extractors.js';

describe('extractPythonBlock', () => {
  it('should extract a class with methods', () => {
    const lines = [
      'class Meme(Base):',
      '    __tablename__ = "memes"',
      '    ',
      '    id = Column(Integer, primary_key=True)',
      '    title = Column(String)',
      '    ',
      '    def method(self):',
      '        return self.title',
      'class Tag(Base):',
      '    pass'
    ];
    
    const result = extractPythonBlock(lines, 0);
    
    expect(result).toEqual([
      'class Meme(Base):',
      '    __tablename__ = "memes"',
      '    ',
      '    id = Column(Integer, primary_key=True)',
      '    title = Column(String)',
      '    ',
      '    def method(self):',
      '        return self.title'
    ]);
  });

  it('should stop at next class definition', () => {
    const lines = [
      'class First:',
      '    value = 1',
      'class Second:',
      '    value = 2'
    ];
    
    const result = extractPythonBlock(lines, 0);
    
    expect(result).toEqual([
      'class First:',
      '    value = 1'
    ]);
  });

  it('should stop at next function definition at same indent level', () => {
    const lines = [
      'def first():',
      '    return 1',
      'def second():',
      '    return 2'
    ];
    
    const result = extractPythonBlock(lines, 0);
    
    expect(result).toEqual([
      'def first():',
      '    return 1'
    ]);
  });

  it('should handle empty lines within block', () => {
    const lines = [
      'class Test:',
      '    value = 1',
      '    ',
      '    ',
      '    def method(self):',
      '        pass',
      'class Next:',
      '    pass'
    ];
    
    const result = extractPythonBlock(lines, 0);
    
    expect(result).toEqual([
      'class Test:',
      '    value = 1',
      '    ',
      '    ',
      '    def method(self):',
      '        pass'
    ]);
  });

  it('should extract class at end of file', () => {
    const lines = [
      'class Last:',
      '    value = 1',
      '    ',
      '    def method(self):',
      '        return self.value'
    ];
    
    const result = extractPythonBlock(lines, 0);
    
    expect(result).toEqual(lines);
  });

  it('should handle async def at same level', () => {
    const lines = [
      'async def first():',
      '    await something()',
      'async def second():',
      '    await other()'
    ];
    
    const result = extractPythonBlock(lines, 0);
    
    expect(result).toEqual([
      'async def first():',
      '    await something()'
    ]);
  });

  it('should not stop at nested class/function', () => {
    const lines = [
      'class Outer:',
      '    value = 1',
      '    ',
      '    class Inner:',
      '        nested = 2',
      '    ',
      '    def method(self):',
      '        pass',
      'class Next:',
      '    pass'
    ];
    
    const result = extractPythonBlock(lines, 0);
    
    expect(result).toEqual([
      'class Outer:',
      '    value = 1',
      '    ',
      '    class Inner:',
      '        nested = 2',
      '    ',
      '    def method(self):',
      '        pass'
    ]);
  });
});

describe('extractTsBlock', () => {
  it('should extract function with braces', () => {
    const lines = [
      'function test() {',
      '  return 42;',
      '}',
      'function next() {',
      '  return 0;',
      '}'
    ];
    
    const result = extractTsBlock(lines, 0);
    
    expect(result).toEqual([
      'function test() {',
      '  return 42;',
      '}'
    ]);
  });

  it('should handle nested braces', () => {
    const lines = [
      'function outer() {',
      '  if (true) {',
      '    const obj = { key: "value" };',
      '  }',
      '  return obj;',
      '}'
    ];
    
    const result = extractTsBlock(lines, 0);
    
    expect(result).toEqual(lines);
  });

  it('should handle object literals', () => {
    const lines = [
      'const config = {',
      '  nested: {',
      '    deep: {',
      '      value: 1',
      '    }',
      '  }',
      '}'
    ];
    
    const result = extractTsBlock(lines, 0);
    
    expect(result).toEqual(lines);
  });

  it('should return all lines if braces never close', () => {
    const lines = [
      'function unclosed() {',
      '  return 42;',
      '  // missing closing brace'
    ];
    
    const result = extractTsBlock(lines, 0);
    
    expect(result).toEqual(lines);
  });

  it('should handle arrow functions', () => {
    const lines = [
      'const handler = () => {',
      '  console.log("test");',
      '};',
      'const next = () => {};'
    ];
    
    const result = extractTsBlock(lines, 0);
    
    expect(result).toEqual([
      'const handler = () => {',
      '  console.log("test");',
      '};'
    ]);
  });

  it('should handle class with methods', () => {
    const lines = [
      'class Test {',
      '  method() {',
      '    return { value: 1 };',
      '  }',
      '}'
    ];
    
    const result = extractTsBlock(lines, 0);
    
    expect(result).toEqual(lines);
  });

  it('should handle single-line blocks', () => {
    const lines = [
      'const obj = { key: "value" };',
      'const next = {};'
    ];
    
    const result = extractTsBlock(lines, 0);
    
    expect(result).toEqual(['const obj = { key: "value" };']);
  });

  it('should handle template literals with braces', () => {
    const lines = [
      'const str = `template ${obj.key}`;',
      'function test() {',
      '  const msg = `hello ${name}`;',
      '  return msg;',
      '}'
    ];
    
    const result = extractTsBlock(lines, 1);
    
    expect(result).toEqual([
      'function test() {',
      '  const msg = `hello ${name}`;',
      '  return msg;',
      '}'
    ]);
  });
});

describe('createCodeBlock', () => {
  it('should create code block with correct structure', () => {
    const content = ['class Test:', '    pass'];
    const block = createCodeBlock('models.py', 10, content, 'python');
    
    expect(block).toEqual({
      path: 'models.py',
      lineNumber: 10,
      content: ['class Test:', '    pass'],
      language: 'python'
    });
  });

  it('should handle typescript language', () => {
    const content = ['function test() {}'];
    const block = createCodeBlock('utils.ts', 5, content, 'typescript');
    
    expect(block).toEqual({
      path: 'utils.ts',
      lineNumber: 5,
      content: ['function test() {}'],
      language: 'typescript'
    });
  });
});
