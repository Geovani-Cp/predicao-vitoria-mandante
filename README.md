# Predição de vitória do mandante no futebol escocês

Este projeto estima, antes do início da partida, a probabilidade de vitória do mandante na primeira divisão escocesa. A análise compara classificadores treinados com ratings Elo e indicadores históricos a duas referências: as odds médias do mercado e a frequência de vitórias do mandante no treino.

**Resultado principal.** Nos 251 jogos do teste cronológico, as odds médias tiveram a maior AUC (0,7405) e os menores erros probabilísticos. O GaussianNB liderou em AUC entre os modelos treinados, e o SVC apresentou o menor Brier e a menor log loss entre esses classificadores.

## Dados e metodologia

A base analisada contém **1.245 partidas** da Football-Data, distribuídas entre as temporadas de **2021/22 a 2026/27**, com a última temporada parcial. O alvo vale 1 para vitória do mandante e 0 para empate ou vitória do visitante. [Fonte dos dados](https://www.football-data.co.uk/data.php)

1. O notebook exploratório combina data e hora em `Kickoff`, ordena os jogos e calcula o rating Elo antes da atualização pelo placar.
2. O notebook de modelagem constrói médias exponenciais a partir de partidas anteriores. As médias sem histórico válido recebem um marcador específico, preservando o significado dos zeros observados.
3. A divisão cronológica usa **994 jogos para treino** e **251 para teste**, com dias inteiros em cada bloco. As buscas ajustam a padronização e a seleção de variáveis dentro das janelas de treino, quando aplicável.
4. A avaliação compara AUC ROC, acurácia, Brier e log loss. A probabilidade de referência do mercado é o inverso da odd média do mandante dividido pela soma dos inversos das três odds de resultado.

## Análise exploratória

### Distribuição dos resultados finais

O gráfico apresenta a contagem de vitórias do mandante (H), empates (D) e vitórias do visitante (A).

![Distribuição dos resultados finais das partidas](imagens/eda/distribuicao-resultados.png)

### Evolução do Elo e horário das partidas

O rating Elo acompanha a evolução da força das equipes ao longo do tempo. O gráfico mostra a trajetória das equipes selecionadas no notebook.

![Evolução do rating Elo das equipes selecionadas](imagens/eda/evolucao-elo.png)

Entre **15h e 17h59**, o mandante venceu **49,2%** dos jogos, a maior taxa bruta. As odds também indicavam a maior expectativa nessa faixa (**47,0%**). A partir das **18h**, a diferença entre a taxa observada e a esperada foi a maior (**+3,3 pontos percentuais**). Essa comparação descreve os jogos observados. Equipes, rodadas e temporadas podem ter composição diferente em cada faixa.

![Vitórias observadas e esperadas do mandante por faixa de horário](imagens/eda/vitorias-mandante-por-horario.png)

## Resultados no teste cronológico

AUC mede a capacidade de ordenar partidas por probabilidade de vitória. Brier e log loss avaliam a qualidade das probabilidades previstas.

| Método | AUC ↑ | Acurácia ↑ | Brier ↓ | Log loss ↓ |
|---|---:|---:|---:|---:|
| Odds médias de mercado | **0,7405** | **68,92%** | **0,2063** | **0,5989** |
| GaussianNB | 0,7135 | 61,75% | 0,2314 | 0,7107 |
| XGBoost otimizado | 0,7096 | 67,33% | 0,2180 | 0,6268 |
| SVC otimizado | 0,6939 | 67,33% | 0,2170 | 0,6235 |
| Regressão logística otimizada | 0,6871 | 64,14% | 0,2212 | 0,6318 |
| KNN otimizado | 0,6863 | 64,94% | 0,2251 | 0,7769 |
| Random Forest otimizado | 0,6740 | 60,56% | 0,2258 | 0,6433 |
| Frequência no treino | 0,5000 | 52,99% | 0,2494 | 0,6919 |

O notebook inclui o teste exato de McNemar com ajuste de Holm para comparar acertos e erros dos métodos nas mesmas partidas. O teste se refere às decisões binárias e à acurácia. A tabela de AUC apresenta uma comparação descritiva.

![Curva ROC do XGBoost inicial](imagens/modelagem/curva-roc-xgboost-inicial.png)

### Calibração das probabilidades

O gráfico relaciona a probabilidade média prevista à proporção observada de vitórias em cada faixa. A diagonal representa calibração ideal, e o tamanho dos pontos indica a quantidade de partidas.

![Curvas de calibração das odds médias, do GaussianNB e do XGBoost](imagens/modelagem/calibracao-probabilidades.png)

Em um experimento separado do ranking, a calibração sigmoide foi ajustada em **200 jogos posteriores aos 794 usados para treinar os classificadores**, com avaliação nos mesmos **251 jogos de teste**. A AUC ficou igual nas duas configurações. A log loss caiu de **1,0814 para 0,6485** no GaussianNB e de **0,6947 para 0,6554** no XGBoost. As odds tiveram log loss de **0,5989**.

### Simulação retrospectiva de retorno

A simulação apostou uma unidade na vitória do mandante quando a probabilidade estimada, multiplicada pela odd `B365H`, superou 1. O preço de pagamento foi o mesmo para todos os métodos.

| Método | Apostas | Lucro líquido (unid.) | ROI |
|---|---:|---:|---:|
| GaussianNB | 170 | −5,17 | −3,04% |
| Frequência no treino | 110 | −3,75 | −3,41% |
| XGBoost otimizado | 106 | −5,89 | −5,56% |
| Odds médias de mercado | 7 | −7,00 | −100,00% |

Todos os métodos simulados tiveram retorno negativo. A frequência de treino perdeu menos unidades, e o GaussianNB teve o ROI menos negativo. A estratégia baseada nas odds médias gerou apenas sete apostas. A base não registra o horário de captura das cotações, e a simulação não inclui custos.

### Retorno por faixa de odd e bootstrap semanal

O GaussianNB obteve **+7,50 unidades em 100 apostas** com odds abaixo de 2,00, um ROI histórico de **+7,50%**. O XGBoost teve lucro nas faixas de 1,50 a 1,99 e de 2,00 a 2,99. Na faixa de 3,00 ou mais, todos os métodos que apostaram tiveram prejuízo.

A tabela mostra o **ROI histórico** e, entre parênteses, o número de apostas. O traço indica que a regra não selecionou partidas naquela faixa.

| Método | 1,01–1,49 | 1,50–1,99 | 2,00–2,99 | 3,00 ou mais |
|---|---:|---:|---:|---:|
| GaussianNB | +7,14% (42) | +7,76% (58) | −15,82% (57) | −28,08% (13) |
| XGBoost | — | +8,30% (10) | +7,70% (37) | −16,22% (59) |
| SVC | −11,18% (11) | −5,41% (27) | −17,37% (30) | −10,75% (56) |
| Regressão logística | −0,86% (7) | −0,53% (17) | −31,00% (32) | −52,16% (37) |
| Random Forest | +1,72% (18) | −12,78% (27) | −6,73% (48) | −35,31% (32) |
| KNN | +6,94% (18) | +1,91% (22) | −10,80% (25) | −42,39% (23) |
| Frequência no treino | — | — | +2,38% (45) | −7,42% (65) |
| Odds médias de mercado | — | — | — | −100,00% (7) |

#### Bootstrap semanal

O bootstrap fez **20.000 reamostragens de 54 semanas**, com reposição. A tabela mostra o lucro mediano, o intervalo central de 95% e a proporção de reamostragens com prejuízo.

| Método | Faixa da odd | Apostas históricas | Lucro mediano | Intervalo central de 95% | Reamostragens com prejuízo |
|---|---|---:|---:|---:|---:|
| GaussianNB | Abaixo de 2,00 | 100 | +7,45 | −5,34 a +20,60 | 12,60% |
| GaussianNB | 1,01–1,49 | 42 | +3,06 | −3,35 a +9,15 | 17,29% |
| GaussianNB | 1,50–1,99 | 58 | +4,38 | −7,42 a +16,74 | 23,16% |
| KNN | 1,01–1,49 | 18 | +1,35 | −3,21 a +5,32 | 26,96% |
| XGBoost | 2,00–2,99 | 37 | +2,70 | −12,71 a +19,04 | 36,89% |
| XGBoost | 1,50–1,99 | 10 | +0,74 | −5,29 a +7,48 | 40,90% |
| Random Forest | 1,01–1,49 | 18 | +0,36 | −4,71 a +5,07 | 43,85% |
| KNN | 1,50–1,99 | 22 | +0,45 | −7,21 a +7,85 | 45,08% |
| Frequência no treino | 2,00–2,99 | 45 | +0,90 | −14,87 a +18,08 | 45,84% |

Todos os intervalos incluem lucro zero. Como as faixas foram escolhidas após observar os resultados do teste, as proporções de prejuízo descrevem a sensibilidade ao histórico e podem ser otimistas para partidas futuras.

## Conclusão

**As odds de mercado foram a melhor referência probabilística no período analisado.** Entre os modelos treinados, o GaussianNB foi o melhor em ordenação por AUC, enquanto o SVC teve os menores erros probabilísticos no ranking. O experimento sigmoide mostrou que é possível reduzir os erros de probabilidade do GaussianNB e do XGBoost nas configurações testadas.

Os resultados são exploratórios porque o período de teste foi consultado durante o desenvolvimento. Uma avaliação confirmatória deve fixar os modelos, os preditores, o método de calibração e as métricas antes de avaliar um período futuro inédito.

## Arquivos e reprodução

| Arquivo | Conteúdo |
|---|---|
| [EDA.ipynb](EDA.ipynb) | Coleta, exploração, Elo pré-jogo e exportação da base tratada |
| [df_tratado.csv](df_tratado.csv) | Partidas, resultados, odds e ratings |
| [predicao_vitoria_mandante.ipynb](predicao_vitoria_mandante.ipynb) | Modelagem, avaliação temporal, McNemar, calibração e simulação de retorno |
| [imagens/eda](imagens/eda) e [imagens/modelagem](imagens/modelagem) | Gráficos exportados dos notebooks |

Use um kernel Python com **pandas, NumPy, SciPy, statsmodels, Matplotlib, Seaborn, scikit-learn, XGBoost e Yellowbrick**. Abra os notebooks a partir da raiz do projeto. Para reproduzir a análise com a base incluída, execute o notebook de modelagem de cima para baixo. Para atualizar a base, execute primeiro o EDA, que baixa os CSVs da fonte e regenera `df_tratado.csv`. Os resultados podem mudar conforme a temporada parcial recebe novos jogos.
