(module 0.1 sample
  (fn add Add (params (a i32) (b i32)) (returns i32) (effects) (failures overflow) (body (add sum (left (arg left a)) (right (arg right b)))))
  (fn choose Choose (params (enabled bool) (x i32)) (returns i32) (effects) (failures overflow) (body (if select (condition (arg cond enabled)) (then (call calladd (function add) (args (arg val x) (const one i32 1)))) (else (const zero i32 0)))))
  (fn less Less (params (a i32) (b i32)) (returns bool) (effects) (failures) (body (lt compare (left (arg left a)) (right (arg right b))))))
